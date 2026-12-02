class DemoModel:
    def __init__(self, data):
        self.data = data
        self.groups = data["groups"]

    def query(self, person=None, kinds=("calls", "funds"), start="", end=""):
        return sorted(
            [
                g
                for g in self.groups
                if g["kind"] in kinds
                and (not person or person in (g["from"], g["to"]))
                and any(
                    (not start or r["time"] >= start) and (not end or r["time"] < end) for r in g["sources"]
                )
            ],
            key=lambda g: (g["time"], g["id"]),
        )

    def get(self, group_id):
        return next((g for g in self.groups if g["id"] == group_id), None)
