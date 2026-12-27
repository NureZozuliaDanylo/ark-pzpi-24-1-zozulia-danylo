"""Administration of data: backups, certificates and reference data files."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Response, status
from fastapi.responses import FileResponse

from app.api.deps import (
    AdminUser,
    BackupServiceDep,
    CertificateServiceDep,
    CropProfileServiceDep,
    require_admin,
)
from app.api.responses import csv_response
from app.schemas.admin import (
    BackupRead,
    CertificateRead,
    CertificateUpload,
    ImportResult,
    SelfSignedRequest,
)

router = APIRouter(prefix="/admin", tags=["administration of data"], dependencies=[Depends(require_admin)])


# ------------------------------------------------------------------ backups
@router.get("/backups", response_model=list[BackupRead])
def list_backups(service: BackupServiceDep) -> list[BackupRead]:
    return service.list_backups()


@router.post("/backups", response_model=BackupRead, status_code=status.HTTP_201_CREATED)
def create_backup(admin: AdminUser, service: BackupServiceDep) -> BackupRead:
    """Save the whole database, including system parameters, to a file on the server."""
    return service.create_backup(admin)


@router.get("/backups/{name}", response_class=FileResponse)
def download_backup(name: str, service: BackupServiceDep) -> FileResponse:
    return FileResponse(service.path_of(name), media_type="application/octet-stream", filename=name)


@router.post("/backups/{name}/restore", status_code=status.HTTP_204_NO_CONTENT)
def restore_backup(name: str, admin: AdminUser, service: BackupServiceDep) -> Response:
    """Replace all data with the backup; the current state is saved first, all sessions are ended."""
    service.restore_backup(admin, name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/backups/{name}", status_code=status.HTTP_204_NO_CONTENT)
def delete_backup(name: str, admin: AdminUser, service: BackupServiceDep) -> Response:
    service.delete_backup(admin, name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ certificates
@router.get("/certificate", response_model=CertificateRead)
def read_certificate(service: CertificateServiceDep) -> CertificateRead:
    """Owner, domains and validity of the TLS certificate; the private key is never returned."""
    return service.read()


@router.put("/certificate", response_model=CertificateRead)
def upload_certificate(
    payload: CertificateUpload, admin: AdminUser, service: CertificateServiceDep
) -> CertificateRead:
    """Replace the certificate and its private key."""
    return service.upload(admin, payload)


@router.post("/certificate/self-signed", response_model=CertificateRead, status_code=status.HTTP_201_CREATED)
def generate_certificate(
    payload: SelfSignedRequest, admin: AdminUser, service: CertificateServiceDep
) -> CertificateRead:
    return service.generate_self_signed(admin, payload)


# ------------------------------------------------------------------ crop profiles
@router.get("/crop-profiles.csv", response_class=Response)
def export_crop_profiles(service: CropProfileServiceDep) -> Response:
    return csv_response(service.export_csv(), "crop-profiles.csv")


@router.put("/crop-profiles.csv", response_model=ImportResult)
def import_crop_profiles(
    admin: AdminUser,
    service: CropProfileServiceDep,
    content: Annotated[bytes, Body(media_type="text/csv")],
) -> ImportResult:
    """Add new crop profiles and update existing ones (they are matched by code)."""
    return service.import_csv(admin, content)
