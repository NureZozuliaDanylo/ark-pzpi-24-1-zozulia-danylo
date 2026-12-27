"""TLS certificate of the server: information, upload and generation of a self-signed one."""

import ipaddress
import os
from datetime import datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import CertificateError, NotFoundError
from app.core.timeutils import utc_now
from app.models import User
from app.schemas.admin import CertificateRead, CertificateUpload, SelfSignedRequest
from app.services.base import BaseService

# The web server reads the certificate and the key from these files.
CERTIFICATE_FILE = "fullchain.pem"
KEY_FILE = "privkey.pem"
PEM = serialization.Encoding.PEM


class CertificateService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.directory = get_settings().data_dir / "certificates"

    def read(self) -> CertificateRead:
        path = self.directory / CERTIFICATE_FILE
        if not path.is_file():
            raise NotFoundError("certificate")
        return _describe(_parse_chain(path.read_bytes())[0], utc_now())

    def upload(self, actor: User, payload: CertificateUpload) -> CertificateRead:
        """Check the certificate and the key before they replace the current ones."""
        chain = _parse_chain(payload.certificate_pem.encode())
        key = _parse_key(payload.private_key_pem.encode())
        certificate = chain[0]
        if _public_bytes(certificate.public_key()) != _public_bytes(key.public_key()):
            raise CertificateError("key_mismatch")
        if not certificate.not_valid_before_utc <= utc_now() < certificate.not_valid_after_utc:
            raise CertificateError("expired")
        return self._save(actor, "certificate.upload", chain, key)

    def generate_self_signed(self, actor: User, payload: SelfSignedRequest) -> CertificateRead:
        """Create a certificate for a local network or testing, where a public one is not available."""
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, payload.domain[:64])])
        now = utc_now()
        certificate = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=payload.valid_days))
            .add_extension(x509.SubjectAlternativeName([_alternative_name(payload.domain)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(key, hashes.SHA256())
        )
        return self._save(actor, "certificate.generate", [certificate], key)

    def _save(self, actor: User, action: str, chain: list[x509.Certificate], key) -> CertificateRead:
        """Write both files; the key is readable only by the account of the server."""
        self.directory.mkdir(parents=True, exist_ok=True)
        key_pem = key.private_bytes(PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        _replace_file(self.directory / KEY_FILE, key_pem, mode=0o600)
        _replace_file(
            self.directory / CERTIFICATE_FILE, b"".join(item.public_bytes(PEM) for item in chain), mode=0o644
        )
        description = _describe(chain[0], utc_now())
        self.audit(actor, action, "certificate", None, fingerprint=description.fingerprint_sha256)
        self.commit()
        return description


def _parse_chain(data: bytes) -> list[x509.Certificate]:
    try:
        return x509.load_pem_x509_certificates(data)
    except ValueError as error:
        raise CertificateError("invalid_pem") from error


def _parse_key(data: bytes):
    """TypeError means that the key is protected with a password."""
    try:
        return serialization.load_pem_private_key(data, password=None)
    except (ValueError, TypeError) as error:
        raise CertificateError("invalid_pem") from error


def _public_bytes(key) -> bytes:
    return key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def _alternative_name(domain: str) -> x509.GeneralName:
    try:
        return x509.IPAddress(ipaddress.ip_address(domain))
    except ValueError:
        return x509.DNSName(domain)


def _replace_file(path: Path, data: bytes, mode: int) -> None:
    """Write to a draft with the right permissions and rename it: readers never see a partial file."""
    draft = path.with_suffix(".new")
    draft.unlink(missing_ok=True)
    with os.fdopen(os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "wb") as file:
        file.write(data)
    draft.replace(path)


def _describe(certificate: x509.Certificate, now: datetime) -> CertificateRead:
    try:
        names = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        domains = [str(item.value) for item in names]
    except x509.ExtensionNotFound:
        domains = []
    return CertificateRead(
        subject=certificate.subject.rfc4514_string(),
        issuer=certificate.issuer.rfc4514_string(),
        domains=domains,
        serial_number=f"{certificate.serial_number:x}",
        valid_from=certificate.not_valid_before_utc,
        valid_to=certificate.not_valid_after_utc,
        days_left=(certificate.not_valid_after_utc - now).days,
        self_signed=certificate.subject == certificate.issuer,
        fingerprint_sha256=certificate.fingerprint(hashes.SHA256()).hex(),
    )
