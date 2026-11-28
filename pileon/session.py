"""Login and label emission. Reads USERNAME/PW (or BSKY_HANDLE/BSKY_APP_PASSWORD) from .env."""

import os
from typing import List

from atproto import Client, models
from atproto_client.models.com.atproto.repo.strong_ref import Main


def get_credentials():
    handle = os.getenv("BSKY_HANDLE") or os.getenv("USERNAME")
    password = os.getenv("PW") or os.getenv("BSKY_APP_PASSWORD")
    if not handle or not password:
        raise SystemExit("Set USERNAME and PW (or BSKY_HANDLE and BSKY_APP_PASSWORD) in .env")
    return handle, password


def login() -> Client:
    handle, password = get_credentials()
    client = Client()
    client.login(handle, password)
    return client


def labeler_proxy(client: Client) -> Client:
    return client.with_proxy("atproto_labeler", client.me.did)


def emit_post_labels(client: Client, labeler_client: Client, post: dict, labels: List[str]):
    data = models.ToolsOzoneModerationEmitEvent.Data(
        created_by=client.me.did,
        event=models.ToolsOzoneModerationDefs.ModEventLabel(create_label_vals=labels, negate_label_vals=[]),
        subject=Main(cid=post["cid"], uri=post["uri"]),
        subject_blob_cids=[],
    )
    return labeler_client.tools.ozone.moderation.emit_event(data)
