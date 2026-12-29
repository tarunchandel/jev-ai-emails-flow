"""Simulated enterprise secret vault abstraction showing configured master password lookups.

Assumes external vaults (e.g., Azure Key Vault, AWS Secrets Manager, HashiCorp Vault)
are pre-configured per custodian/issuer. Never exposes plaintext secrets to logs, UI,
or AI model prompts — callers only receive metadata references and unlock status.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass(frozen=True)
class VaultEntryMeta:
    """Safe, secret-free metadata describing a configured vault key."""

    key_id: str
    provider: str
    label: str
    custodian_domains: tuple[str, ...] = field(default_factory=tuple)
    last_rotated: str = "2027-01-01"
    status: str = "CONFIGURED"

    def to_dict(self) -> Dict[str, object]:
        return {
            "key_id": self.key_id,
            "provider": self.provider,
            "label": self.label,
            "custodian_domains": list(self.custodian_domains),
            "last_rotated": self.last_rotated,
            "status": self.status,
        }


DEFAULT_CONFIGURED_KEYS: List[VaultEntryMeta] = [
    VaultEntryMeta(
        key_id="vault:bny-mellon-master",
        provider="Azure Key Vault",
        label="BNY Mellon Custody Master Key",
        custodian_domains=("bnymellon.com", "bny.com"),
        last_rotated="2027-01-02",
    ),
    VaultEntryMeta(
        key_id="vault:euroclear-master",
        provider="Azure Key Vault",
        label="Euroclear Notice Archive Key",
        custodian_domains=("euroclear.com",),
        last_rotated="2027-01-05",
    ),
    VaultEntryMeta(
        key_id="vault:jpmorgan-master",
        provider="HashiCorp Vault",
        label="J.P. Morgan Asset Servicing Key",
        custodian_domains=("jpmorgan.com", "jpmchase.com"),
        last_rotated="2027-01-04",
    ),
    VaultEntryMeta(
        key_id="vault:dtcc-master",
        provider="HashiCorp Vault",
        label="DTCC Corporate Actions Key",
        custodian_domains=("dtcc.com",),
        last_rotated="2027-01-03",
    ),
]


class ConfiguredVaultService:
    """Simulated secret vault service demonstrating pre-configured master password retrieval."""

    def __init__(self, entries: Optional[List[VaultEntryMeta]] = None):
        self._entries = list(entries) if entries is not None else list(DEFAULT_CONFIGURED_KEYS)

    def list_metadata(self) -> List[VaultEntryMeta]:
        """Return safe metadata for all configured vault keys (never returns raw secret values)."""
        return list(self._entries)

    def lookup_for_attachment(
        self,
        sender: str,
        filename: str = "",
        subject: str = "",
    ) -> Optional[VaultEntryMeta]:
        """Match an encrypted attachment/sender to a pre-configured custodian vault key.

        Intentionally does NOT fall back to a blanket key for unknown/unmapped senders
        so the pipeline cleanly demonstrates the `PENDING_PASSWORD` HITL exception branch.
        """
        sender_lower = (sender or "").lower()
        domain = sender_lower.split("@", 1)[1].strip("> ") if "@" in sender_lower else sender_lower
        context = f"{filename} {subject}".lower()

        # First match by custodian sender domain
        for entry in self._entries:
            if any(d in domain for d in entry.custodian_domains):
                return entry

        # Secondary check for explicit custodian mention inside filename/subject
        for entry in self._entries:
            if any(d.split(".")[0] in context for d in entry.custodian_domains):
                return entry

        return None

    def fetch_and_verify_secret_handle(self, key_id: str) -> bool:
        """Simulate secure server-side vault fetch for decryption in memory.

        Returns True when the key exists and is active/configured in the vault.
        The raw secret is never returned to UI layers or LLM prompts.
        """
        return any(e.key_id == key_id and e.status == "CONFIGURED" for e in self._entries)
