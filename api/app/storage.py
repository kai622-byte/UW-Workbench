"""S3-compatible object storage for original documents (MinIO in development).

M0 only makes sure the bucket exists and reports whether storage is reachable.
Uploads arrive with intake in M1.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.config import get_settings

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

log = logging.getLogger(__name__)


def get_client() -> S3Client | None:
    settings = get_settings()
    if not settings.s3_endpoint_url:
        return None
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name=settings.s3_region,
        config=Config(connect_timeout=3, read_timeout=5, retries={"max_attempts": 2}),
    )


def ensure_bucket() -> None:
    """Create the documents bucket if it is missing. Safe to call on every start."""
    client = get_client()
    if client is None:
        return
    bucket = get_settings().s3_bucket
    try:
        client.head_bucket(Bucket=bucket)
    except ClientError:
        client.create_bucket(Bucket=bucket)
        log.info("created bucket %s", bucket)


def status() -> str:
    """ "ok", "unavailable" or "not_configured", for the health endpoint."""
    client = get_client()
    if client is None:
        return "not_configured"
    try:
        client.head_bucket(Bucket=get_settings().s3_bucket)
    except (BotoCoreError, ClientError):
        return "unavailable"
    return "ok"
