import csv
import json
import os
import uuid
from datetime import datetime, timezone
from bson import ObjectId
from bson.errors import InvalidId
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.core.files.storage import default_storage
from django.http import HttpResponse
from django.shortcuts import redirect, render
from matching.scoring import rank_equipment, rank_materials
from .db import check_mongo_connection, get_db
from .forms import (
    EquipmentListingForm,
    FeedbackForm,
    MaterialListingForm,
    ProfileAddressForm,
    RequestSubmissionForm,
    UserRegistrationForm,
)
from .locations_data import DISTRICT_SUBDISTRICTS

ALLOWED_STATUSES = ["submitted", "accepted", "completed", "rejected", "cancelled"]


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _save_upload(uploaded_file, subfolder: str) -> str:
    if not uploaded_file:
        return ""
    ext = os.path.splitext(uploaded_file.name)[1].lower()
    filename = f"{subfolder}/{uuid.uuid4().hex}{ext}"
    saved_path = default_storage.save(filename, uploaded_file)
    return f"{settings.MEDIA_URL}{saved_path}".replace("\\", "/")


def _user_near_location(db, username: str) -> str:
    profile = db["users_profile"].find_one({"username": username}) or {}
    addr = profile.get("address") or {}
    return addr.get("sub_district") or addr.get("village") or addr.get("district") or ""


def _dates_overlap(start_a: str, end_a: str, start_b: str, end_b: str) -> bool:
    if not (start_a and end_a and start_b and end_b):
        return False
    return start_a <= end_b and end_a >= start_b


def _ratings_by_item(db) -> dict:
    grouped = {}
    for fb in db["feedback_and_metrics"].find({}):
        title = fb.get("item_title", "")
        if not title:
            continue
        grouped.setdefault(title, []).append(int(fb.get("rating", 0)))
    summaries = {}
    for title, scores in grouped.items():
        if scores:
            summaries[title] = {
                "avg": round(sum(scores) / len(scores), 1),
                "count": len(scores),
            }
    return summaries


def _find_listing(db, req_type: str, listing_id: str, item_title: str):
    collection_name = "material_listings" if req_type == "material_exchange" else "equipment_listings"
    col = db[collection_name]

    if listing_id and ObjectId.is_valid(listing_id):
        doc = col.find_one({"_id": ObjectId(listing_id)})
        if doc:
            return doc, collection_name

    if item_title:
        doc = col.find_one({"title": item_title})
        if doc:
            return doc, collection_name

    return None, collection_name


def _apply_material_completion_stock(db, req_doc, used_kg: int):
    if used_kg <= 0:
        return None

    mat_doc, _ = _find_listing(
        db,
        "material_exchange",
        req_doc.get("listing_id", ""),
        req_doc.get("item_title", ""),
    )
    if not mat_doc:
        return None

    current_qty = int(mat_doc.get("quantity_kg", 0))
    if used_kg > current_qty:
        return (
            f"Requested {used_kg} kg exceeds remaining {current_qty} kg on "
            f"'{mat_doc.get('title')}'. Stock was not over-deducted; please review quantity."
        )

    new_qty = current_qty - used_kg
    new_status = "fulfilled" if new_qty == 0 else "open"
    db["material_listings"].update_one(
        {"_id": mat_doc["_id"]},
        {"$set": {"quantity_kg": new_qty, "status": new_status}},
    )
    return None


def home(request):
    mongo_ok, mongo_status = check_mongo_connection()
    counts = {"equipment": 0, "materials": 0, "requests": 0, "completed": 0}
    featured_equipment = []
    featured_materials = []

    if mongo_ok:
        db = get_db()
        counts["equipment"] = db["equipment_listings"].count_documents({})
        counts["materials"] = db["material_listings"].count_documents({})
        counts["requests"] = db["requests"].count_documents({})
        counts["completed"] = db["requests"].count_documents({"status": "completed"})
        featured_equipment = list(db["equipment_listings"].find({}).limit(3))
        featured_materials = list(db["material_listings"].find({}).limit(3))

    return render(
        request,
        "portal/home.html",
        {
            "mongo_ok": mongo_ok,
            "mongo_status": mongo_status,
            "counts": counts,
            "featured_equipment": featured_equipment,
            "featured_materials": featured_materials,
        },
    )


def user_login_view(request):
    if request.user.is_authenticated:
        return redirect("admin_dashboard" if request.user.is_staff else "user_dashboard")

    if request.method == "POST":
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Welcome back, {user.username}!")
            return redirect("admin_dashboard" if user.is_staff else "user_dashboard")
    else:
        form = AuthenticationForm()

    for field in form.fields.values():
        field.widget.attrs.update({"class": "form-control"})

    return render(request, "registration/login.html", {"form": form})


def admin_login_view(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect("admin_dashboard")

    if request.method == "POST":
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            if not user.is_staff:
                messages.error(request, "This account does not have Administrator privileges.")
            else:
                login(request, user)
                messages.success(request, f"Logged in as Administrator ({user.username}).")
                return redirect("admin_dashboard")
    else:
        form = AuthenticationForm()

    for field in form.fields.values():
        field.widget.attrs.update({"class": "form-control"})

    return render(request, "registration/admin_login.html", {"form": form})


def register_user(request):
    if request.method == "POST":
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            db = get_db()
            db["users_profile"].insert_one(
                {
                    "username": user.username,
                    "full_name": form.cleaned_data["full_name"],
                    "phone": form.cleaned_data.get("phone", ""),
                    "address": {
                        "district": form.cleaned_data["district"],
                        "sub_district": form.cleaned_data["sub_district"],
                        "village": form.cleaned_data["village"],
                        "pincode": form.cleaned_data["pincode"],
                    },
                    "watchlist": {"equipment": [], "materials": []},
                    "role": "farmer_user",
                }
            )
            login(request, user)
            messages.success(request, "Registration complete! Your profile and address were saved.")
            return redirect("user_dashboard")
    else:
        form = UserRegistrationForm()

    return render(
        request,
        "registration/register.html",
        {
            "form": form,
            "district_map_json": json.dumps(DISTRICT_SUBDISTRICTS),
        },
    )


@login_required(login_url="login")
def toggle_watchlist(request, category: str, item_id: str):
    if category not in {"equipment", "materials"}:
        return redirect("home")
    db = get_db()
    profile = db["users_profile"].find_one({"username": request.user.username}) or {}
    wl = profile.get("watchlist") or {"equipment": [], "materials": []}
    current_list = wl.get(category, [])
    if item_id in current_list:
        current_list.remove(item_id)
        messages.info(request, "Removed from your watchlist.")
    else:
        current_list.append(item_id)
        messages.success(request, "Saved to your watchlist.")
    wl[category] = current_list
    db["users_profile"].update_one(
        {"username": request.user.username},
        {"$set": {"watchlist": wl}},
        upsert=True,
    )
    return redirect(request.META.get("HTTP_REFERER") or "user_dashboard")


@login_required(login_url="login")
def user_dashboard(request):
    if request.user.is_staff:
        return redirect("admin_dashboard")

    db = get_db()
    profile = db["users_profile"].find_one({"username": request.user.username}) or {}
    addr = profile.get("address") or {}

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "update_address":
            addr_form = ProfileAddressForm(request.POST)
            if addr_form.is_valid():
                db["users_profile"].update_one(
                    {"username": request.user.username},
                    {
                        "$set": {
                            "full_name": addr_form.cleaned_data["full_name"],
                            "phone": addr_form.cleaned_data.get("phone", ""),
                            "address": {
                                "district": addr_form.cleaned_data["district"],
                                "sub_district": addr_form.cleaned_data["sub_district"],
                                "village": addr_form.cleaned_data["village"],
                                "pincode": addr_form.cleaned_data["pincode"],
                            },
                        }
                    },
                    upsert=True,
                )
                messages.success(request, "Address and profile updated.")
            else:
                messages.error(request, "Please check your address fields (valid district, taluka, and 6-digit PIN).")
            return redirect("user_dashboard")

        item_id = request.POST.get("item_id", "")
        if ObjectId.is_valid(item_id):
            oid = ObjectId(item_id)
            if action == "delete_own_equipment":
                db["equipment_listings"].delete_one({"_id": oid, "owner_username": request.user.username})
                messages.success(request, "Equipment listing deleted.")
            elif action == "edit_own_equipment":
                price_raw = request.POST.get("rental_price_per_day", "").strip()
                avail_from = request.POST.get("available_from", "").strip()
                avail_to = request.POST.get("available_to", "").strip()
                updates = {}
                if price_raw.isdigit() and int(price_raw) > 0:
                    updates["rental_price_per_day"] = int(price_raw)
                if avail_from:
                    updates["available_from"] = avail_from
                if avail_to:
                    updates["available_to"] = avail_to
                if updates:
                    db["equipment_listings"].update_one(
                        {"_id": oid, "owner_username": request.user.username},
                        {"$set": updates},
                    )
                    messages.success(request, "Equipment listing updated.")
            elif action == "delete_own_material":
                db["material_listings"].delete_one({"_id": oid, "owner_username": request.user.username})
                messages.success(request, "Material listing deleted.")
            elif action == "edit_own_material":
                qty_raw = request.POST.get("quantity_kg", "").strip()
                intended_use = request.POST.get("intended_use", "").strip()
                updates = {}
                if qty_raw.isdigit() and int(qty_raw) >= 0:
                    updates["quantity_kg"] = int(qty_raw)
                    updates["status"] = "fulfilled" if int(qty_raw) == 0 else "open"
                if intended_use:
                    updates["intended_use"] = intended_use
                if updates:
                    db["material_listings"].update_one(
                        {"_id": oid, "owner_username": request.user.username},
                        {"$set": updates},
                    )
                    messages.success(request, "Material listing updated.")
        return redirect("user_dashboard")

    addr_form = ProfileAddressForm(
        initial={
            "full_name": profile.get("full_name", request.user.username),
            "phone": profile.get("phone", ""),
            "district": addr.get("district", ""),
            "sub_district": addr.get("sub_district", ""),
            "village": addr.get("village", ""),
            "pincode": addr.get("pincode", ""),
        }
    )

    my_equipment = []
    for eq in db["equipment_listings"].find({"owner_username": request.user.username}):
        eq["id_str"] = str(eq["_id"])
        my_equipment.append(eq)

    my_materials = []
    for mat in db["material_listings"].find({"owner_username": request.user.username}):
        mat["id_str"] = str(mat["_id"])
        my_materials.append(mat)

    my_requests = list(db["requests"].find({"requester_name": request.user.username}))
    incoming_material_requests = list(
        db["requests"].find(
            {
                "request_type": "material_exchange",
                "owner_username": request.user.username,
            }
        )
    )
    for r in incoming_material_requests:
        r["id_str"] = str(r["_id"])

    wl = profile.get("watchlist") or {"equipment": [], "materials": []}
    saved_eq_ids = [ObjectId(i) for i in wl.get("equipment", []) if ObjectId.is_valid(i)]
    saved_mat_ids = [ObjectId(i) for i in wl.get("materials", []) if ObjectId.is_valid(i)]
    saved_equipment = list(db["equipment_listings"].find({"_id": {"$in": saved_eq_ids}})) if saved_eq_ids else []
    saved_materials = list(db["material_listings"].find({"_id": {"$in": saved_mat_ids}})) if saved_mat_ids else []

    completed_exchanges = [
        r for r in my_requests
        if r.get("request_type") == "material_exchange" and r.get("status") == "completed"
    ]
    recorded_material_kg = sum(
        r.get("quantity_or_days", 0)
        for r in completed_exchanges
        if isinstance(r.get("quantity_or_days"), (int, float))
    )

    return render(
        request,
        "portal/user_dashboard.html",
        {
            "profile": profile,
            "addr_form": addr_form,
            "district_map_json": json.dumps(DISTRICT_SUBDISTRICTS),
            "my_equipment": my_equipment,
            "my_materials": my_materials,
            "my_requests": my_requests,
            "incoming_material_requests": incoming_material_requests,
            "saved_equipment": saved_equipment,
            "saved_materials": saved_materials,
            "recorded_material_kg": recorded_material_kg,
        },
    )


@user_passes_test(lambda u: u.is_authenticated and u.is_staff, login_url="admin_login")
def admin_dashboard(request):
    db = get_db()

    if request.method == "POST":
        action = request.POST.get("action")
        target_id = request.POST.get("target_id", "")
        target_username = request.POST.get("target_username", "").strip()

        if action == "delete_user":
            if not target_username or target_username == request.user.username:
                messages.error(request, "You cannot remove your own currently logged-in account.")
                return redirect("admin_dashboard")

            db["users_profile"].delete_one({"username": target_username})
            User.objects.filter(username=target_username, is_superuser=False).delete()
            messages.success(request, f"User '{target_username}' removed.")
            return redirect("admin_dashboard")

        try:
            if action == "delete_equipment":
                db["equipment_listings"].delete_one({"_id": ObjectId(target_id)})
                messages.success(request, "Equipment listing removed by Admin.")
            elif action == "delete_material":
                db["material_listings"].delete_one({"_id": ObjectId(target_id)})
                messages.success(request, "Material listing removed by Admin.")
        except InvalidId:
            messages.error(request, "Invalid item ID.")
        return redirect("admin_dashboard")

    equipment_items = list(db["equipment_listings"].find({}))
    for e in equipment_items:
        e["id_str"] = str(e["_id"])

    material_items = list(db["material_listings"].find({}))
    for m in material_items:
        m["id_str"] = str(m["_id"])

    all_requests = list(db["requests"].find({}))
    user_profiles = list(db["users_profile"].find({}))
    feedback_list = list(db["feedback_and_metrics"].find({}))
    total_django_users = User.objects.count()

    completed_bookings = sum(
        1 for r in all_requests
        if r.get("request_type") == "equipment_booking" and r.get("status") == "completed"
    )
    completed_exchanges = sum(
        1 for r in all_requests
        if r.get("request_type") == "material_exchange" and r.get("status") == "completed"
    )
    recorded_material_kg = sum(
        r.get("quantity_or_days", 0)
        for r in all_requests
        if r.get("request_type") == "material_exchange"
        and r.get("status") == "completed"
        and isinstance(r.get("quantity_or_days"), (int, float))
    )

    status_counts = {st: 0 for st in ALLOWED_STATUSES}
    for r in all_requests:
        st = r.get("status", "submitted")
        if st in status_counts:
            status_counts[st] += 1

    chart_data = {
        "labels": [st.title() for st in ALLOWED_STATUSES],
        "values": [status_counts[st] for st in ALLOWED_STATUSES],
        "listing_labels": ["Equipment", "Materials", "Requests"],
        "listing_values": [len(equipment_items), len(material_items), len(all_requests)],
    }

    return render(
        request,
        "portal/admin_dashboard.html",
        {
            "equipment_items": equipment_items,
            "material_items": material_items,
            "all_requests": all_requests,
            "user_profiles": user_profiles,
            "feedback_list": feedback_list,
            "total_django_users": total_django_users,
            "completed_bookings": completed_bookings,
            "completed_exchanges": completed_exchanges,
            "recorded_material_kg": recorded_material_kg,
            "estimated_residue_diverted_kg": round(recorded_material_kg * 0.85, 1),
            "estimated_booking_cost_savings_inr": completed_bookings * 400,
            "chart_data_json": json.dumps(chart_data),
        },
    )


@user_passes_test(lambda u: u.is_authenticated and u.is_staff, login_url="admin_login")
def export_report_csv(request):
    db = get_db()
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="agriloop_report.csv"'
    writer = csv.writer(response)

    writer.writerow(["Section", "Title / Item", "Type / Status", "Location / Requester", "Qty or Rate"])
    for eq in db["equipment_listings"].find({}):
        writer.writerow([
            "Equipment",
            eq.get("title", ""),
            eq.get("equipment_type", ""),
            eq.get("location", ""),
            f"INR {eq.get('rental_price_per_day', 0)}/day",
        ])
    for mat in db["material_listings"].find({}):
        writer.writerow([
            "Material",
            mat.get("title", ""),
            mat.get("material_type", ""),
            mat.get("collection_location", ""),
            f"{mat.get('quantity_kg', 0)} kg",
        ])
    for req in db["requests"].find({}):
        writer.writerow([
            "Request",
            req.get("item_title", ""),
            req.get("status", ""),
            req.get("requester_name", ""),
            req.get("quantity_or_days", 0),
        ])
    return response


@login_required(login_url="login")
def equipment_list(request):
    db = get_db()
    if request.method == "POST":
        form = EquipmentListingForm(request.POST, request.FILES)
        if form.is_valid():
            data = {k: v for k, v in form.cleaned_data.items() if k != "photo"}
            data["available_from"] = data["available_from"].isoformat()
            data["available_to"] = data["available_to"].isoformat()
            data["photo_url"] = _save_upload(form.cleaned_data.get("photo"), "equipment")
            data["status"] = "available"
            data["owner_username"] = request.user.username
            db["equipment_listings"].insert_one(data)
            messages.success(request, "Equipment listing added to MongoDB.")
            return redirect("equipment_list")
    else:
        form = EquipmentListingForm()

    near_loc = _user_near_location(db, request.user.username)
    location_filter = near_loc if (request.GET.get("near_me") == "1" and near_loc) else request.GET.get("location", "").strip()
    selected_type = request.GET.get("type", "").strip()
    max_price = request.GET.get("max_price", "").strip()
    search_q = request.GET.get("q", "").strip()
    sort_by = request.GET.get("sort", "").strip()

    query = {}
    if selected_type:
        query["equipment_type"] = selected_type
    if location_filter:
        query["location"] = {"$regex": location_filter, "$options": "i"}
    if max_price.isdigit():
        query["rental_price_per_day"] = {"$lte": int(max_price)}
    if search_q:
        query["$or"] = [
            {"title": {"$regex": search_q, "$options": "i"}},
            {"description": {"$regex": search_q, "$options": "i"}},
        ]

    cursor = db["equipment_listings"].find(query)
    if sort_by == "price_asc":
        cursor = cursor.sort("rental_price_per_day", 1)
    elif sort_by == "price_desc":
        cursor = cursor.sort("rental_price_per_day", -1)

    profile = db["users_profile"].find_one({"username": request.user.username}) or {}
    saved_ids = set((profile.get("watchlist") or {}).get("equipment", []))
    ratings = _ratings_by_item(db)

    listings = []
    for doc in cursor:
        doc["id_str"] = str(doc["_id"])
        doc["is_saved"] = doc["id_str"] in saved_ids
        doc["rating_info"] = ratings.get(doc.get("title", ""))
        listings.append(doc)

    return render(
        request,
        "portal/equipment_list.html",
        {
            "form": form,
            "listings": listings,
            "selected_type": selected_type,
            "location_filter": location_filter,
            "max_price": max_price,
            "search_q": search_q,
            "sort_by": sort_by,
            "near_loc": near_loc,
        },
    )


@login_required(login_url="login")
def material_list(request):
    db = get_db()
    if request.method == "POST":
        form = MaterialListingForm(request.POST, request.FILES)
        if form.is_valid():
            data = {k: v for k, v in form.cleaned_data.items() if k != "photo"}
            data["photo_url"] = _save_upload(form.cleaned_data.get("photo"), "materials")
            data["status"] = "open"
            data["owner_username"] = request.user.username
            db["material_listings"].insert_one(data)
            messages.success(request, "Material listing added to MongoDB.")
            return redirect("material_list")
    else:
        form = MaterialListingForm()

    near_loc = _user_near_location(db, request.user.username)
    location_filter = near_loc if (request.GET.get("near_me") == "1" and near_loc) else request.GET.get("location", "").strip()
    selected_type = request.GET.get("type", "").strip()
    intended_use = request.GET.get("intended_use", "").strip()
    search_q = request.GET.get("q", "").strip()
    sort_by = request.GET.get("sort", "").strip()

    query = {}
    if selected_type:
        query["material_type"] = selected_type
    if intended_use:
        query["intended_use"] = {"$regex": intended_use, "$options": "i"}
    if location_filter:
        query["collection_location"] = {"$regex": location_filter, "$options": "i"}
    if search_q:
        query["$or"] = [
            {"title": {"$regex": search_q, "$options": "i"}},
            {"collection_notes": {"$regex": search_q, "$options": "i"}},
        ]

    cursor = db["material_listings"].find(query)
    if sort_by == "qty_desc":
        cursor = cursor.sort("quantity_kg", -1)
    elif sort_by == "qty_asc":
        cursor = cursor.sort("quantity_kg", 1)

    profile = db["users_profile"].find_one({"username": request.user.username}) or {}
    saved_ids = set((profile.get("watchlist") or {}).get("materials", []))
    ratings = _ratings_by_item(db)

    listings = []
    for doc in cursor:
        doc["id_str"] = str(doc["_id"])
        doc["is_saved"] = doc["id_str"] in saved_ids
        doc["rating_info"] = ratings.get(doc.get("title", ""))
        listings.append(doc)

    return render(
        request,
        "portal/material_list.html",
        {
            "form": form,
            "listings": listings,
            "selected_type": selected_type,
            "intended_use": intended_use,
            "location_filter": location_filter,
            "search_q": search_q,
            "sort_by": sort_by,
            "near_loc": near_loc,
        },
    )


@login_required(login_url="login")
def matching_view(request):
    db = get_db()
    mode = request.GET.get("mode", "equipment")
    near_loc = _user_near_location(db, request.user.username)

    if request.GET.get("near_me") == "1" and near_loc:
        location = near_loc
    elif "location" in request.GET:
        location = request.GET.get("location", "").strip()
    else:
        location = near_loc

    if mode == "materials":
        min_qty_raw = request.GET.get("min_qty", "").strip()
        criteria = {
            "material_type": request.GET.get("material_type", "").strip(),
            "location": location,
            "intended_use": request.GET.get("intended_use", "").strip(),
            "min_quantity_kg": int(min_qty_raw) if min_qty_raw.isdigit() else None,
        }
        ranked_items = rank_materials(list(db["material_listings"].find({})), criteria)
    else:
        mode = "equipment"
        max_price_raw = request.GET.get("max_price", "").strip()
        criteria = {
            "equipment_type": request.GET.get("equipment_type", "").strip(),
            "location": location,
            "max_price": int(max_price_raw) if max_price_raw.isdigit() else None,
            "needed_date": request.GET.get("needed_date", "").strip(),
        }
        ranked_items = rank_equipment(list(db["equipment_listings"].find({})), criteria)

    return render(
        request,
        "portal/matching.html",
        {
            "mode": mode,
            "criteria": criteria,
            "ranked_items": ranked_items,
            "near_loc": near_loc,
        },
    )


@login_required(login_url="login")
def requests_tracker(request):
    db = get_db()
    feedback_form = FeedbackForm()

    available_materials = []
    for m in db["material_listings"].find({}):
        m["id_str"] = str(m["_id"])
        available_materials.append(m)

    available_equipment = []
    for e in db["equipment_listings"].find({}):
        e["id_str"] = str(e["_id"])
        available_equipment.append(e)

    selected_listing_id = ""
    selected_item_title = ""
    selected_request_type = "material_exchange"
    selected_listing_meta = None

    if request.method == "POST":
        action = request.POST.get("action", "create")

        if action == "update_status":
            req_id = request.POST.get("request_id", "")
            new_status = request.POST.get("status", "")
            if new_status in ALLOWED_STATUSES:
                try:
                    req_doc = db["requests"].find_one({"_id": ObjectId(req_id)})
                    if req_doc:
                        current_status = req_doc.get("status")
                        if current_status in {"completed", "cancelled"} and not request.user.is_staff:
                            messages.warning(
                                request,
                                f"This order is already '{current_status}' and locked from further status edits.",
                            )
                            return redirect("requests_tracker")

                        is_material = req_doc.get("request_type") == "material_exchange"
                        owner_name = req_doc.get("owner_username", "")
                        if is_material and owner_name and owner_name != request.user.username and not request.user.is_staff:
                            messages.error(
                                request,
                                f"Only the material owner ({owner_name}) can accept or cancel this material request.",
                            )
                            return redirect("requests_tracker")

                        db["requests"].update_one(
                            {"_id": ObjectId(req_id)},
                            {
                                "$set": {
                                    "status": new_status,
                                    "updated_by": request.user.username,
                                },
                                "$push": {
                                    "status_history": {
                                        "status": new_status,
                                        "by": request.user.username,
                                        "at": _now_iso(),
                                    }
                                },
                            },
                        )
                        if new_status == "completed" and current_status != "completed" and is_material:
                            used_kg = int(req_doc.get("quantity_or_days") or 0)
                            stock_warning = _apply_material_completion_stock(db, req_doc, used_kg)
                            if stock_warning:
                                messages.warning(request, stock_warning)

                        messages.success(request, f"Request status updated to '{new_status}'.")
                except InvalidId:
                    messages.error(request, "Invalid request ID.")
            return redirect("requests_tracker")

        if action == "submit_feedback":
            fb_form = FeedbackForm(request.POST)
            req_id = request.POST.get("request_id", "")
            item_title = request.POST.get("item_title", "")
            if fb_form.is_valid() and item_title:
                db["feedback_and_metrics"].insert_one(
                    {
                        "request_id": req_id,
                        "item_title": item_title,
                        "reviewer": request.user.username,
                        "rating": int(fb_form.cleaned_data["rating"]),
                        "comment": fb_form.cleaned_data.get("comment", ""),
                        "created_at": _now_iso(),
                    }
                )
                messages.success(request, "Feedback & collection note recorded.")
            return redirect("requests_tracker")

        form = RequestSubmissionForm(request.POST)
        post_listing_id = request.POST.get("listing_id", "").strip()
        post_type = request.POST.get("request_type", "material_exchange").strip()
        post_title = request.POST.get("item_title", "").strip()

        matched_doc, _ = _find_listing(db, post_type, post_listing_id, post_title)
        if matched_doc:
            post_listing_id = str(matched_doc["_id"])
            post_title = matched_doc.get("title", post_title)

        if form.is_valid():
            payload = form.cleaned_data.copy()
            payload["request_type"] = post_type if post_type in {"equipment_booking", "material_exchange"} else payload["request_type"]
            payload["listing_id"] = post_listing_id
            payload["item_title"] = post_title or payload["item_title"]
            payload["requester_name"] = request.user.username
            payload["fulfillment_mode"] = request.POST.get("fulfillment_mode", "farm_pickup").strip() or "farm_pickup"
            payload["preferred_slot"] = request.POST.get("preferred_slot", "morning").strip() or "morning"

            start_str = payload["start_date"].isoformat() if payload.get("start_date") else ""
            end_str = payload["end_date"].isoformat() if payload.get("end_date") else ""
            payload["start_date"] = start_str
            payload["end_date"] = end_str

            if payload["request_type"] == "equipment_booking" and start_str and end_str:
                existing = db["requests"].find(
                    {
                        "item_title": payload["item_title"],
                        "status": {"$in": ["accepted", "completed"]},
                    }
                )
                for ex in existing:
                    if _dates_overlap(start_str, end_str, ex.get("start_date", ""), ex.get("end_date", "")):
                        messages.warning(
                            request,
                            f"Date overlap warning: '{payload['item_title']}' already has a confirmed booking overlapping {start_str} to {end_str}.",
                        )

            if matched_doc and matched_doc.get("owner_username"):
                payload["owner_username"] = matched_doc.get("owner_username", "")

            if payload["request_type"] == "material_exchange" and matched_doc:
                avail_kg = int(matched_doc.get("quantity_kg", 0))
                if int(payload["quantity_or_days"]) > avail_kg:
                    messages.warning(
                        request,
                        f"Quantity note: Requested {payload['quantity_or_days']} kg, while {avail_kg} kg is currently listed.",
                    )

            payload["status"] = "submitted"
            payload["status_history"] = [
                {"status": "submitted", "by": request.user.username, "at": _now_iso()}
            ]
            db["requests"].insert_one(payload)
            messages.success(
                request,
                f"Material request sent to owner ({payload.get('owner_username') or 'listing owner'})."
                if payload["request_type"] == "material_exchange"
                else "Booking request submitted and saved to MongoDB.",
            )
            return redirect("requests_tracker")
    else:
        raw_type = request.GET.get("type", "").strip()
        selected_request_type = raw_type if raw_type in {"equipment_booking", "material_exchange"} else "material_exchange"
        selected_listing_id = request.GET.get("listing_id", "").strip()
        selected_item_title = request.GET.get("item", "").strip()

        matched_doc, _ = _find_listing(
            db, selected_request_type, selected_listing_id, selected_item_title
        )
        if matched_doc:
            selected_listing_id = str(matched_doc["_id"])
            selected_item_title = matched_doc.get("title", selected_item_title)
            selected_listing_meta = {
                "id_str": selected_listing_id,
                "title": selected_item_title,
                "owner_username": matched_doc.get("owner_username", ""),
                "location": matched_doc.get("collection_location") or matched_doc.get("location") or "",
                "quantity_kg": matched_doc.get("quantity_kg"),
                "rental_price_per_day": matched_doc.get("rental_price_per_day"),
            }

        form = RequestSubmissionForm(
            initial={
                "requester_name": request.user.username,
                "request_type": selected_request_type,
                "item_title": selected_item_title,
            }
        )

    status_filter = request.GET.get("status", "").strip()
    default_scope = "all" if request.user.is_staff else "involved"
    scope_filter = request.GET.get("scope", default_scope).strip()

    query = {}
    if status_filter in ALLOWED_STATUSES:
        query["status"] = status_filter

    if not request.user.is_staff or scope_filter != "all":
        if scope_filter == "my_sent":
            query["requester_name"] = request.user.username
        elif scope_filter == "my_materials":
            query["request_type"] = "material_exchange"
            query["owner_username"] = request.user.username
        elif scope_filter == "incoming":
            query["owner_username"] = request.user.username
        else:
            query["$or"] = [
                {"requester_name": request.user.username},
                {"owner_username": request.user.username},
            ]

    existing_feedback = {
        fb.get("request_id"): fb
        for fb in db["feedback_and_metrics"].find({"reviewer": request.user.username})
        if fb.get("request_id")
    }

    requests_list = []
    for doc in db["requests"].find(query):
        doc["id_str"] = str(doc["_id"])
        doc["feedback"] = existing_feedback.get(doc["id_str"])
        doc["match_mode"] = "materials" if doc.get("request_type") == "material_exchange" else "equipment"
        is_locked = doc.get("status") in {"completed", "cancelled"} and not request.user.is_staff
        doc["can_manage_status"] = (
            not is_locked
            and (
                request.user.is_staff
                or doc.get("request_type") != "material_exchange"
                or not doc.get("owner_username")
                or doc.get("owner_username") == request.user.username
            )
        )
        requests_list.append(doc)

    return render(
        request,
        "portal/requests_tracker.html",
        {
            "form": form,
            "feedback_form": feedback_form,
            "requests_list": requests_list,
            "status_filter": status_filter,
            "scope_filter": scope_filter,
            "statuses": ALLOWED_STATUSES,
            "selected_listing_id": selected_listing_id,
            "selected_item_title": selected_item_title,
            "selected_request_type": selected_request_type,
            "selected_listing_meta": selected_listing_meta,
            "available_materials": available_materials,
            "available_equipment": available_equipment,
        },
    )