"""People, identifiers and graph nodes.

A *person* is the owner label of one or more imported files (e.g. 沈海辰 owns a call file and a bank
file). Each person carries the identifiers seen as "own" numbers/cards in their files, the account-
holder names seen there (aliases, unverified) and handset IMEIs. Every link records its basis, so the
analyst can see why a number or card was attributed to someone.

Node keys:
  p:<person>                 imported person
  x:<identifier>             external counterparty (not an imported file owner)
  c:<category>:<person>      pseudo counterparty for bank rows without one (cash, fees, …)
"""

from collections import Counter, defaultdict


class Person:
    def __init__(self, label):
        self.label = label
        self.phones = Counter()
        self.cards = Counter()
        self.aliases = Counter()
        self.devices = Counter()
        self.files = set()
        self.prefixes = {}  # damaged identifier prefix -> original text

    @property
    def key(self):
        return "p:" + self.label

    def identifiers(self):
        return list(self.phones) + list(self.cards)

    def summary(self):
        alias = "、".join(a for a in self.aliases if a and a != self.label)
        return dict(
            label=self.label,
            phones=sorted(self.phones),
            cards=sorted(self.cards),
            aliases=dict(self.aliases),
            alias_note=f"表内户名/机主另见：{alias}（未核实）" if alias else "",
            devices=dict(self.devices),
            files=sorted(self.files),
        )


class Entities:
    def __init__(self, records):
        self.persons = {}
        self.id_index = {}  # identifier -> (person label, basis)
        self.peer_names = defaultdict(Counter)
        for r in records:
            p = self.persons.setdefault(r["owner"], Person(r["owner"]))
            p.files.add(r["file"])
            own = r.get("owner_id", "")
            if own:
                (p.phones if r["kind"] == "calls" else p.cards)[own] += 1
                if r.get("own_id_prefix"):
                    p.prefixes[r["own_id_prefix"]] = own
            if r.get("own_name"):
                p.aliases[r["own_name"]] += 1
            if r.get("imei"):
                p.devices[r["imei"]] += 1
            if r.get("peer_id") and r.get("peer_name"):
                self.peer_names[r["peer_id"]][r["peer_name"]] += 1
        for p in self.persons.values():
            for ident in p.identifiers():
                self.id_index.setdefault(ident, (p.label, "本人文件中的号码/卡号"))

    def resolve(self, identifier):
        """Return (node key, basis). Unknown identifiers become external nodes."""
        if not identifier:
            return "", ""
        hit = self.id_index.get(identifier)
        if hit:
            return "p:" + hit[0], hit[1]
        digits = identifier.replace(" ", "")
        for p in self.persons.values():
            for prefix, original in p.prefixes.items():
                if len(prefix) >= 12 and digits.startswith(prefix):
                    return p.key, f"候选：本人卡号在源表中精度受损（{original}），按前 {len(prefix)} 位匹配"
        return "x:" + identifier, ""

    def label(self, key):
        if key.startswith("p:"):
            return key[2:]
        if key.startswith("c:"):
            return key.split(":", 2)[1]
        if key.startswith("x:"):
            ident = key[2:]
            names = self.peer_names.get(ident)
            name = names.most_common(1)[0][0] if names else "未记载姓名"
            if "e+" in ident.lower():
                return f"{name} · 号码精度受损"
            return f"{name} · {ident[-4:]}"
        if key.startswith("o:"):
            return key.split("|", 1)[1]
        return key

    def full_label(self, key):
        if key.startswith("x:"):
            names = self.peer_names.get(key[2:])
            return ("/".join(names) if names else "未记载姓名") + "  " + key[2:]
        if key.startswith("c:"):
            _, cat, owner = key.split(":", 2)
            return f"{cat}（{owner} 账单中无对手账号的记录）"
        return self.label(key)

    def shared_devices(self):
        """IMEIs seen under more than one person, and people with several handsets."""
        by_device = defaultdict(dict)
        for p in self.persons.values():
            for imei, n in p.devices.items():
                by_device[imei][p.label] = n
        shared = {d: owners for d, owners in by_device.items() if len(owners) > 1}
        multi = {p.label: dict(p.devices) for p in self.persons.values() if len(p.devices) > 1}
        return shared, multi


def node_kind(key):
    return {"p": "person", "x": "external", "c": "pseudo", "o": "other"}.get(key[:1], "external")
