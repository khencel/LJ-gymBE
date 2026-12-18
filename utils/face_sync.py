import base64

import requests
from django.conf import settings

from apps.users.services import add_target_face, delete_target_face


def enroll_member_face(member):
    """Idagdag ang mukha ng member sa device at i-save ang person_id.
    Hindi nagra-raise; nagbabalik ng dict na may 'success'."""
    if not member.profile_picture:
        return {"success": False, "error": "No profile picture"}

    info = member.personal_info or {}
    name = f"{info.get('first_name', '')} {info.get('last_name', '')}".strip()

    try:
        member.profile_picture.open("rb")
        image_bytes = member.profile_picture.read()
        member.profile_picture.close()
    except Exception as e:
        return {"success": False, "error": f"Cannot read picture: {e}"}

    # burahin ang lumang mukha para walang duplicate
    if member.person_id:
        delete_target_face(member.person_id)

    result = add_target_face(
        name=name,
        image_bytes=image_bytes,
        sex=str(info.get("gender", "male")).lower(),
        telephone=info.get("contact_number", ""),
        list_type="whiteList",
    )
    print("FACE ENROLL:", result, flush=True)

    if result.get("success") and result.get("person_id"):
        member.person_id = result["person_id"]
        member.save(update_fields=["person_id", "updated_at"])

    return result




def edit_target_face(member):
    """
    I-update ang existing face record sa TVT gamit ang Members instance.
    Flask ang bahala sa XML conversion at communication sa TVT device.
    """

    if not member.person_id:
        return {
            "success": False,
            "error": "Member has no person_id"
        }

    info = member.personal_info or {}

    first_name = info.get("first_name", "")
    last_name = info.get("last_name", "")

    name = f"{first_name} {last_name}".strip()

    # Convert profile picture to Base64
    image_base64 = None

    if member.profile_picture:
        try:
            member.profile_picture.open("rb")

            try:
                image_bytes = member.profile_picture.read()
            finally:
                member.profile_picture.close()

            image_base64 = base64.b64encode(
                image_bytes
            ).decode("utf-8")

        except Exception as e:
            return {
                "success": False,
                "error": f"Cannot read profile picture: {str(e)}"
            }
    list_type = "whiteList" if member.is_active else "blackList"
    # Payload na tatanggapin ng Flask
    payload = {
        "name": name,
        "sex": str(info.get("gender", "male")).lower(),
        "age": int(info.get("age", 0) or 0),
        "telephone": info.get("contact_number", ""),
        "list_type": list_type,
        "job_number": str(info.get("job_number", "")),
        "identify_number": str(info.get("identify_number", "")),
        "comment": str(info.get("comment", "")),
    }

    # Isama lang kapag may profile picture
    if image_base64:
        payload["image"] = image_base64

    try:
        response = requests.post(
            f"{settings.TVT_PROXY_URL}/edit-face/{member.person_id}",
            json=payload,
            timeout=60
        )

        response.raise_for_status()

        result = response.json()

        print("TVT EDIT RESULT:", result, flush=True)

        return result

    except requests.RequestException as e:
        print("TVT EDIT ERROR:", str(e), flush=True)

        return {
            "success": False,
            "error": str(e)
        }
        
        

from apps.members.models import Members


def block_target_face(person_id):
    try:
        member = Members.objects.get(person_id=person_id)

        info = member.personal_info or {}

        name = f"{info.get('first_name', '')} {info.get('last_name', '')}".strip()

        response = requests.post(
            f"{settings.TVT_PROXY_URL}/edit-face/{person_id}",
            json={
                "name": name,
                "list_type": "blackList",
            },
            timeout=30
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("success"):
            return {
                "success": False,
                "error": result.get("error")
            }

        return result

    except Members.DoesNotExist:
        return {
            "success": False,
            "error": f"Member with person_id {person_id} not found"
        }

    except requests.RequestException as e:
        return {
            "success": False,
            "error": str(e)
        }
        

def delete_target_face(person_id):
    try:
        response = requests.post(
            f"{settings.TVT_PROXY_URL}/delete-face/{person_id}",
            timeout=30
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("success"):
            return {
                "success": False,
                "error": result.get("error", "Failed to delete face")
            }

        return result

    except requests.RequestException as e:
        return {
            "success": False,
            "error": str(e)
        }