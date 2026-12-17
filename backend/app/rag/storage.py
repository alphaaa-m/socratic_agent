"""Private originals, accessed only by the FastAPI server."""

from uuid import UUID

import httpx

BUCKET = "maiexis-documents"
MIME = {"pdf": "application/pdf", "md": "text/markdown", "txt": "text/plain"}


class DocumentStorage:
    def __init__(self, url, key, transport=None):
        self.client = httpx.Client(
            base_url=url.rstrip("/") + "/storage/v1/",
            headers={"apikey": key},
            timeout=25,
            transport=transport,
        )

    def ensure_private(self):
        path = f"bucket/{BUCKET}"
        response = self.client.get(path)
        if response.status_code in (400, 404):
            created = self.client.post(
                "bucket",
                json={
                    "id": BUCKET,
                    "name": BUCKET,
                    "public": False,
                    "allowed_mime_types": list(MIME.values()),
                    "file_size_limit": 10485760,
                },
            )
            if created.status_code not in (400, 409):
                created.raise_for_status()
            response = self.client.get(path)
        response.raise_for_status()
        if response.json().get("public") is not False:
            raise RuntimeError("The document bucket must be private.")

    def upload(self, document_id, ext, content):
        self.ensure_private()
        path = f"object/{BUCKET}/{UUID(str(document_id))}.{ext}"
        self.client.post(
            path, content=content, headers={"Content-Type": MIME[ext]}
        ).raise_for_status()

    def delete(self, document_id, ext):
        key = f"{UUID(str(document_id))}.{ext}"
        self.client.request(
            "DELETE", f"object/{BUCKET}", json={"prefixes": [key]}
        ).raise_for_status()
