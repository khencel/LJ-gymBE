from dotenv import load_dotenv
load_dotenv()

import os
import xml.etree.ElementTree as ET

import requests
from flask import Flask, jsonify,request


import base64
import xml.etree.ElementTree as ET
import requests

from io import BytesIO
from PIL import Image

ALLOWED_LIST_TYPES = {"strangerList", "whiteList", "blackList"}
ALLOWED_SEX = {"male", "female"}

app = Flask(__name__)


TVT_HOST = os.getenv("TVT_HOST", "192.168.1.5")
TVT_USER = os.getenv("TVT_USER", "admin")
TVT_PASSWORD = os.getenv("TVT_PASSWORD")



@app.post("/delete-face/<int:person_id>")
def delete_face_api(person_id):
    try:
        r = requests.post(
            f"http://{TVT_HOST}/DeleteTargetFace",
            data=delete_face_xml(person_id).encode("utf-8"),
            auth=(TVT_USER, TVT_PASSWORD),
            headers={"Content-Type": "text/plain;charset=UTF-8"},
            timeout=10,
        )

        root = ET.fromstring(r.content)
        success = root.attrib.get("status") == "success"

        return jsonify(
            success=success,
            person_id=person_id,
            error_code=root.attrib.get("errorCode"),
        ), (200 if success else 400)

    except (requests.RequestException, ET.ParseError) as e:
        return jsonify(success=False, error=str(e)), 502


def delete_face_xml(person_id):
    return f"""<?xml version="1.0" encoding="utf-8"?>
<config xmlns="http://www.ipc.com/ver10" version="1.0">
    <deleteAction>
        <deleteType type="deleteType">byPersonID</deleteType>
        <personID type="uint32">{int(person_id)}</personID>
    </deleteAction>
</config>"""
    


def cdata(value) -> str:
    """Gumawa ng CDATA section; ligtas laban sa ']]>' sa loob ng value."""
    text = "" if value is None else str(value)
    text = text.replace("]]>", "]]]]><![CDATA[>")
    return f"<![CDATA[{text}]]>"


@app.post("/add-face")
def add_face():
    data = request.get_json(silent=True) or {}
    # --- Required fields ---
    name = data.get("name")
    image_b64 = data.get("image")  # base64 ng JPG
    if not name or not image_b64:
        return jsonify(success=False, error="'name' at 'image' ay required"), 400

    # Tanggalin ang data URI prefix kung meron
    if image_b64.lstrip().startswith("data:") and "," in image_b64:
        image_b64 = image_b64.split(",", 1)[1]
    image_b64 = "".join(image_b64.split())

    try:
        img_bytes = base64.b64decode(image_b64, validate=True)
    except Exception:
        return jsonify(success=False, error="Invalid base64 image"), 400
    
    
    try:
        with Image.open(BytesIO(img_bytes)) as im:
            if im.format != "JPEG":
                return jsonify(success=False, error="Image must be JPG"), 400
            width, height = im.size
    except Exception:
        return jsonify(success=False, error="Invalid image file"), 400

    size = len(img_bytes)

    # --- Optional fields na may default ---
    list_type = data.get("list_type", "strangerList")
    if list_type not in ALLOWED_LIST_TYPES:
        return jsonify(success=False, error=f"list_type must be one of {sorted(ALLOWED_LIST_TYPES)}"), 400

    sex = data.get("sex", "male")
    if sex not in ALLOWED_SEX:
        return jsonify(success=False, error=f"sex must be one of {sorted(ALLOWED_SEX)}"), 400

    try:
        age = int(data.get("age", 0))
        picture_num = int(data.get("picture_num", 1))
    except (TypeError, ValueError):
        return jsonify(success=False, error="age and picture_num must be integers"), 400

    job_number = data.get("job_number", "")
    identify_number = data.get("identify_number", "")
    telephone = data.get("telephone", "")
    comment = data.get("comment", "")
    size = len(img_bytes)

    body = f"""<?xml version="1.0" encoding="utf-8" ?><config version="1.0" xmlns="http://www.ipc.com/ver10"><types><listType><enum>strangerList</enum><enum>whiteList</enum><enum>blackList</enum></listType><sexType><enum>male</enum><enum>female</enum></sexType><formatType><enum>jpg</enum></formatType></types><personInfo><listType type="listType">{list_type}</listType><name type="string" maxLen="127" dataType="sensitive">{cdata(name)}</name><sex type="sexType">{sex}</sex><age type="uint32">{age}</age><jobNumber type="string" maxLen="31" dataType="sensitive">{cdata(job_number)}</jobNumber><password type="string" encryptType="aes"><![CDATA[]]></password><accessType type="accessType">FaceMatch</accessType><identifyNumber type="string" maxLen="127" dataType="sensitive">{cdata(identify_number)}</identifyNumber><telephone type="string" maxLen="63" dataType="sensitive">{cdata(telephone)}</telephone><comment type="string" maxLen="63">{cdata(comment)}</comment></personInfo><faceImgs type="list" maxCount="5" count="1">
        <item>
            <pictureData type="string" maxLen="273080">{cdata(image_b64)}</pictureData>
            <pictureNum type="uint32">{picture_num}</pictureNum>
            <width type="uint32">{width}</width>
            <height type="uint32">{height}</height>
            <format type="formatType">jpg</format>
            <size type="uint32">{size}</size>
        </item>
    </faceImgs></config>"""

    try:
        r = requests.post(
            f"http://{TVT_HOST}/AddTargetFace",
            data=body.encode("utf-8"),
            auth=(TVT_USER, TVT_PASSWORD),
            headers={"Content-Type": "text/plain;charset=UTF-8"},
            timeout=15,
        )
    except requests.RequestException as e:
        return jsonify(success=False, error=f"Cannot reach device: {e}"), 502

    print("STATUS:", r.status_code, flush=True)
    print("HEADERS:", dict(r.headers), flush=True)
    print("BODY:", r.text[:1000], flush=True)

    try:
        root = ET.fromstring(r.content)
    except ET.ParseError:
        return jsonify(
            success=False,
            error="Device did not return XML",
            http_status=r.status_code,
            www_authenticate=r.headers.get("WWW-Authenticate"),
            device_response=r.text[:1000],
        ), 502
        
        
    ns = {"c": "http://www.ipc.com/ver10"}
    item = root.find(".//c:resultInfo/c:item", ns)
    item_status = item.findtext("c:status", namespaces=ns) if item is not None else None
    person_id = item.findtext("c:personID", namespaces=ns) if item is not None else None

    ok = root.attrib.get("status") == "success" and item_status == "0"

    return jsonify(
        success=ok,
        person_id=int(person_id) if person_id else None,
        item_status=item_status,
        error_code=root.attrib.get("errorCode"),
        device_response=None if ok else r.text[:1000],
    ), (200 if ok else 400)


    
    

def edit_body(data, person_id, img_b64=None, width=0, height=0, size=0):
    list_type = data.get("list_type", "strangerList")
    sex = data.get("sex", "male")

    faces = ""
    if img_b64:
        faces = (
            '<faceImgs type="list" maxCount="5" count="1"><item>'
            f'<pictureData type="string" maxLen="273080">{cdata(img_b64)}</pictureData>'
            '<pictureNum type="uint32">1</pictureNum>'
            f'<width type="uint32">{width}</width>'
            f'<height type="uint32">{height}</height>'
            '<format type="formatType">jpg</format>'
            f'<size type="uint32">{size}</size>'
            '</item></faceImgs>'
        )

    return (
        '<?xml version="1.0" encoding="utf-8" ?>'
        '<config version="1.0" xmlns="http://www.ipc.com/ver10">'
        '<types>'
        '<listType><enum>strangerList</enum><enum>whiteList</enum><enum>blackList</enum></listType>'
        '<sexType><enum>male</enum><enum>female</enum></sexType>'
        '<formatType><enum>jpg</enum></formatType>'
        '</types>'

        f'<personID type="uint32">{int(person_id)}</personID>'

        '<personInfo>'
        f'<listType type="listType">{list_type}</listType>'
        f'<name type="string" maxLen="127" dataType="sensitive">{cdata(data.get("name", ""))}</name>'
        f'<sex type="sexType">{sex}</sex>'
        f'<age type="uint32">{int(data.get("age", 0))}</age>'
        f'<jobNumber type="string" maxLen="31" dataType="unsensitive">{cdata(data.get("job_number", ""))}</jobNumber>'
        '<password type="string" encryptType="aes"><![CDATA[]]></password>'
        '<accessType type="accessType">FaceMatch</accessType>'
        f'<identifyNumber type="string" maxLen="127" dataType="unsensitive">{cdata(data.get("identify_number", ""))}</identifyNumber>'
        f'<telephone type="string" maxLen="63" dataType="unsensitive">{cdata(data.get("telephone", ""))}</telephone>'
        f'<comment type="string" maxLen="63">{cdata(data.get("comment", ""))}</comment>'
        '</personInfo>'

        f'{faces}'
        '</config>'
    )


@app.post("/edit-face/<int:person_id>")
def edit_face(person_id):
    data = request.get_json(silent=True) or {}
    if not data.get("name"):
        return jsonify(success=False, error="'name' is required"), 400

    img_b64 = width = height = size = None
    if data.get("image"):
        img_b64 = data["image"]
        if img_b64.lstrip().startswith("data:") and "," in img_b64:
            img_b64 = img_b64.split(",", 1)[1]
        img_b64 = "".join(img_b64.split())
        try:
            img_bytes = base64.b64decode(img_b64, validate=True)
            with Image.open(BytesIO(img_bytes)) as im:
                if im.format != "JPEG":
                    return jsonify(success=False, error="Image must be JPG"), 400
                width, height = im.size
            size = len(img_bytes)
        except Exception:
            return jsonify(success=False, error="Invalid image"), 400

    body = edit_body(data, person_id, img_b64, width, height, size)

    try:
        r = requests.post(
            f"http://{TVT_HOST}/EditTargetFace",
            data=body.encode("utf-8"),
            auth=(TVT_USER, TVT_PASSWORD),
            headers={"Content-Type": "text/plain;charset=UTF-8"},
            timeout=15,
        )
        root = ET.fromstring(r.content)
    except (requests.RequestException, ET.ParseError) as e:
        return jsonify(success=False, error=str(e)), 502

    ok = root.attrib.get("status") == "success"
    return jsonify(
        success=ok,
        person_id=person_id,
        error_code=root.attrib.get("errorCode"),
        device_response=None if ok else r.text[:1000],
    ), (200 if ok else 400)
    
    
if __name__ == "__main__":
    import logging
    from waitress import serve

    logging.basicConfig(level=logging.INFO)
    print("Starting on http://0.0.0.0:5000 ...", flush=True)
    serve(app, host="0.0.0.0", port=5000, threads=8)
    
