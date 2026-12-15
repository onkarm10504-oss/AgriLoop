from datetime import date


def _location_score(target_location: str, item_location: str) -> tuple[int, str]:
    target = (target_location or "").strip().lower()
    current = (item_location or "").strip().lower()
    if not target:
        return 10, "No location preference specified (neutral score)"
    if target == current:
        return 25, "Exact location match"
    if target in current or current in target:
        return 18, "Partial / nearby area match"
    return 5, "Different location"


def score_equipment_listing(listing: dict, criteria: dict) -> dict:
    score = 0
    reasons = []

    req_type = (criteria.get("equipment_type") or "").strip().lower()
    item_type = (listing.get("equipment_type") or "").strip().lower()
    if req_type:
        if req_type == item_type:
            score += 35
            reasons.append(f"Matches equipment type ({item_type})")
        else:
            reasons.append(f"Different equipment type ({item_type})")
    else:
        score += 15
        reasons.append("Any equipment type accepted")

    loc_pts, loc_reason = _location_score(criteria.get("location", ""), listing.get("location", ""))
    score += loc_pts
    reasons.append(loc_reason)

    max_price = criteria.get("max_price")
    price = listing.get("rental_price_per_day")
    if max_price is not None and isinstance(price, (int, float)):
        if price <= max_price:
            score += 20
            reasons.append(f"Within budget (₹{price}/day <= ₹{max_price}/day)")
        else:
            score += 5
            reasons.append(f"Above budget (₹{price}/day > ₹{max_price}/day)")
    else:
        score += 10
        reasons.append("No daily price cap set")

    needed_date = (criteria.get("needed_date") or "").strip()
    avail_from = (listing.get("available_from") or "").strip()
    avail_to = (listing.get("available_to") or "").strip()
    if needed_date and avail_from and avail_to:
        if avail_from <= needed_date <= avail_to:
            score += 20
            reasons.append(f"Available on {needed_date}")
        else:
            reasons.append(f"Listed window {avail_from} to {avail_to}")
    elif listing.get("status", "available") == "available":
        score += 12
        reasons.append("Marked as available")

    return {
        "listing": listing,
        "score": min(score, 100),
        "reasons": reasons,
    }


def score_material_listing(listing: dict, criteria: dict) -> dict:
    score = 0
    reasons = []

    req_type = (criteria.get("material_type") or "").strip().lower()
    item_type = (listing.get("material_type") or "").strip().lower()
    if req_type:
        if req_type == item_type:
            score += 30
            reasons.append(f"Matches material type ({item_type})")
        else:
            reasons.append(f"Different material type ({item_type})")
    else:
        score += 12
        reasons.append("Any material type accepted")

    loc_pts, loc_reason = _location_score(
        criteria.get("location", ""),
        listing.get("collection_location", ""),
    )
    score += loc_pts
    reasons.append(f"Collection: {loc_reason}")

    req_qty = criteria.get("min_quantity_kg")
    avail_qty = listing.get("quantity_kg", 0)
    if req_qty is not None and isinstance(avail_qty, (int, float)):
        if avail_qty >= req_qty:
            score += 25
            reasons.append(f"Meets quantity need ({avail_qty} kg >= {req_qty} kg)")
        elif avail_qty > 0:
            score += 10
            reasons.append(f"Partial quantity available ({avail_qty} kg < {req_qty} kg)")
    else:
        score += 12
        reasons.append(f"{avail_qty} kg listed")

    req_use = (criteria.get("intended_use") or "").strip().lower()
    item_use = (listing.get("intended_use") or "").strip().lower()
    if req_use:
        if req_use in item_use or item_use in req_use:
            score += 20
            reasons.append(f"Aligns with intended use ({listing.get('intended_use')})")
        else:
            reasons.append(f"Listed intended use: {listing.get('intended_use')}")
    else:
        score += 10
        reasons.append("No specific intended use filter")

    return {
        "listing": listing,
        "score": min(score, 100),
        "reasons": reasons,
    }


def rank_equipment(listings: list[dict], criteria: dict) -> list[dict]:
    scored = [score_equipment_listing(item, criteria) for item in listings]
    return sorted(scored, key=lambda entry: entry["score"], reverse=True)


def rank_materials(listings: list[dict], criteria: dict) -> list[dict]:
    scored = [score_material_listing(item, criteria) for item in listings]
    return sorted(scored, key=lambda entry: entry["score"], reverse=True)