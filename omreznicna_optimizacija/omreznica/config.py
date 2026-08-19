"""
config.py – Python ekvivalent q_parms, fnParm, q_cfg, fn_read_row.

Parametri in konfiguracija se v Python okolju shranjujejo v JSON datotekah
(privzeto: parms.json, cfg.json) ali kot okoljske spremenljivke.
Logika je 1:1 z Power Query:
  - q_parms   → ParmStore.vse()
  - fnParm    → ParmStore.get(key, default)
  - q_cfg     → CfgStore.vse()
  - fn_read_row → CfgStore.get(query_name)
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Dict, Optional


# ---------------------------------------------------------------------------
# Parametri (q_parms / fnParm)
# ---------------------------------------------------------------------------

@dataclass
class Parameter:
    """Ena vrstica iz tbl_parms."""
    key: str
    value: Optional[str]
    type: Optional[str]     # "text" | "number" | "date" | "logical"
    enabled: bool = True
    note: Optional[str] = None

    def typed_value(self, default: Any = None) -> Any:
        """
        Vrni vrednost z ustreznim tipom.
        Ekvivalent fnParm logike v Power Query.
        """
        raw = self.value
        if raw is None:
            return default
        typ = (self.type or "").strip().lower()
        if typ == "number":
            try:
                return float(raw)
            except (ValueError, TypeError):
                return default
        if typ == "date":
            try:
                return date.fromisoformat(raw)
            except (ValueError, TypeError):
                return default
        if typ == "logical":
            return raw.strip().lower() in ("true", "1", "yes", "da")
        return str(raw)


class ParmStore:
    """
    Shramba parametrov – ekvivalent q_parms / fnParm.
    Naloži parametre iz JSON datoteke ali slovarja.

    JSON format:
    [
      {"key": "ENTSOE_SecurityToken", "value": "abc123", "type": "text", "enabled": true},
      ...
    ]
    """

    def __init__(self, parametri: Dict[str, Parameter] | None = None):
        self._parms: Dict[str, Parameter] = parametri or {}

    @classmethod
    def iz_json(cls, pot: str | Path) -> "ParmStore":
        """Naloži parametre iz JSON datoteke."""
        with open(pot, encoding="utf-8") as f:
            podatki = json.load(f)
        return cls.iz_seznama(podatki)

    @classmethod
    def iz_seznama(cls, seznam: list) -> "ParmStore":
        """Naloži parametre iz seznama slovarjev (tbl_parms oblika)."""
        parms: Dict[str, Parameter] = {}
        for v in seznam:
            key = (v.get("Key") or v.get("key") or "").strip()
            if not key:
                continue
            enabled = v.get("Enabled", v.get("enabled", True))
            if enabled is False:
                continue
            parms[key] = Parameter(
                key=key,
                value=str(v.get("Value", v.get("value", "")) or ""),
                type=v.get("Type", v.get("type")),
                enabled=bool(enabled),
                note=v.get("Note", v.get("note")),
            )
        return cls(parms)

    @classmethod
    def iz_env(cls, prefix: str = "") -> "ParmStore":
        """
        Naloži parametre iz okoljskih spremenljivk.
        Z prefix="" so parametri: ENTSOE_SecurityToken, MOJELEKTRO_ApiToken …
        """
        parms: Dict[str, Parameter] = {}
        for k, v in os.environ.items():
            if not prefix or k.startswith(prefix):
                key = k[len(prefix):]
                parms[key] = Parameter(key=key, value=v, type="text")
        return cls(parms)

    def get(self, key: str, default: Any = None) -> Any:
        """
        Vrni vrednost parametra po ključu.
        Ekvivalent fnParm(key, default) v Power Query.
        """
        p = self._parms.get(key)
        if p is None:
            return default
        return p.typed_value(default)

    def vse(self) -> list[Parameter]:
        """Vrni vse aktivne parametre (ekvivalent q_parms)."""
        return list(self._parms.values())


# ---------------------------------------------------------------------------
# Konfiguracija queryjev (q_cfg / fn_read_row)
# ---------------------------------------------------------------------------

@dataclass
class CfgVrstica:
    """Ena vrstica iz tbl_cfg (konfiguracija posameznega queryja)."""
    query_name: str
    enabled: bool = True
    trigger_type: str = "always"   # "always" | "when_new_date"
    trigger_source: Optional[str] = None
    notes: Optional[str] = None


class CfgStore:
    """
    Shramba konfiguracije queryjev – ekvivalent q_cfg / fn_read_row.

    JSON format:
    [
      {"QueryName": "entsoe", "Enabled": true, "TriggerType": "always", ...},
      ...
    ]
    """

    def __init__(self, vrstice: Dict[str, CfgVrstica] | None = None):
        self._cfg: Dict[str, CfgVrstica] = vrstice or {}

    @classmethod
    def privzeti(cls) -> "CfgStore":
        """Privzeta konfiguracija (vsi queriji aktivni, trigger=always)."""
        ime_queryjev = [
            "q_koledar", "entsoe", "q_mojElektro", "mojElektro",
            "entsoeMap", "mojElektroMap", "q_opt_moc", "q_omreznina",
        ]
        vrstice = {
            q: CfgVrstica(query_name=q) for q in ime_queryjev
        }
        # mojElektroMap in entsoeMap se osvežita samo ob novih podatkih
        vrstice["entsoeMap"].trigger_type = "when_new_date"
        vrstice["entsoeMap"].trigger_source = "mojElektro"
        vrstice["mojElektroMap"].trigger_type = "when_new_date"
        vrstice["mojElektroMap"].trigger_source = "mojElektro"
        return cls(vrstice)

    @classmethod
    def iz_json(cls, pot: str | Path) -> "CfgStore":
        with open(pot, encoding="utf-8") as f:
            podatki = json.load(f)
        return cls.iz_seznama(podatki)

    @classmethod
    def iz_seznama(cls, seznam: list) -> "CfgStore":
        vrstice: Dict[str, CfgVrstica] = {}
        for v in seznam:
            qn = (v.get("QueryName", v.get("query_name", "")) or "").strip()
            if not qn:
                continue
            vrstice[qn] = CfgVrstica(
                query_name=qn,
                enabled=bool(v.get("Enabled", v.get("enabled", True))),
                trigger_type=(v.get("TriggerType", v.get("trigger_type", "always")) or "always").strip().lower(),
                trigger_source=v.get("TriggerSource", v.get("trigger_source")),
                notes=v.get("Notes", v.get("notes")),
            )
        return cls(vrstice)

    def get(self, query_name: str) -> Optional[CfgVrstica]:
        """
        Vrni CfgVrstica za dani query.
        Ekvivalent fn_read_row(q) v Power Query.
        Returns None, če query ni v konfiguraciji.
        """
        return self._cfg.get(query_name)

    def vse(self) -> list[CfgVrstica]:
        """Vrni vse vrstice konfiguracije (ekvivalent q_cfg)."""
        return sorted(self._cfg.values(), key=lambda r: r.query_name)

    def je_aktiven(self, query_name: str) -> bool:
        """Vrni True, če je query omogočen."""
        r = self.get(query_name)
        return r.enabled if r else True


# ---------------------------------------------------------------------------
# Privzeta globalna instanca (za enostavno uporabo brez inicializacije)
# ---------------------------------------------------------------------------

_privzeti_parms: Optional[ParmStore] = None
_privzeta_cfg: Optional[CfgStore] = None


def nastaviparms(store: ParmStore) -> None:
    """Nastavi globalno instanco ParmStore."""
    global _privzeti_parms
    _privzeti_parms = store


def parm(key: str, default: Any = None) -> Any:
    """
    Globalna fnParm funkcija – vrni vrednost parametra.
    Ekvivalent fnParm(key, default) v Power Query.
    """
    global _privzeti_parms
    if _privzeti_parms is None:
        _privzeti_parms = ParmStore()
    return _privzeti_parms.get(key, default)
