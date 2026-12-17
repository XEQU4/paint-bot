"""Bot settings kept in a small JSON file: staff and the chosen spreadsheet."""
import asyncio
import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Staff:
    id: int
    name: str


@dataclass
class State:
    staff: list[Staff] = field(default_factory=list)
    spreadsheet_id: str = ""
    worksheet: str = ""  # empty: the first sheet

    @property
    def spreadsheet_url(self) -> str:
        return f"https://docs.google.com/spreadsheets/d/{self.spreadsheet_id}/edit" if self.spreadsheet_id else ""


class Storage:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = asyncio.Lock()
        self.state = self._load()

    def _load(self) -> State:
        if not self.path.exists():
            return State()
        raw = json.loads(self.path.read_text(encoding="utf-8-sig"))
        # the old bot stored staff as [id, name] pairs under "users"
        staff = raw.get("staff") or [{"id": s[0], "name": s[1]} for s in raw.get("users", [])]
        spreadsheet_id = raw.get("spreadsheet_id", raw.get("table_id", ""))
        if spreadsheet_id == "DEFAULT TABLE ID":
            spreadsheet_id = ""
        return State(
            staff=[Staff(int(s["id"]), str(s["name"])) for s in staff],
            spreadsheet_id=spreadsheet_id,
            worksheet=raw.get("worksheet", raw.get("list", "")),
        )

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # write to a temporary file first, so a crash never leaves half a file
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(asdict(self.state), file, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def is_staff(self, user_id: int) -> bool:
        return any(s.id == user_id for s in self.state.staff)

    async def add_staff(self, user_id: int, name: str) -> bool:
        async with self._lock:
            if self.is_staff(user_id):
                return False
            self.state.staff.append(Staff(user_id, name))
            self._save()
            return True

    async def remove_staff(self, user_id: int) -> Staff | None:
        async with self._lock:
            for member in self.state.staff:
                if member.id == user_id:
                    self.state.staff.remove(member)
                    self._save()
                    return member
            return None

    async def set_spreadsheet(self, spreadsheet_id: str) -> None:
        async with self._lock:
            self.state.spreadsheet_id = spreadsheet_id
            self.state.worksheet = ""
            self._save()

    async def set_worksheet(self, worksheet: str) -> None:
        async with self._lock:
            self.state.worksheet = worksheet
            self._save()
