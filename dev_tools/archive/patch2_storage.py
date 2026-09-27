import re

with open("system_logic/core/storage.py", "r") as f:
    content = f.read()

content = content.replace("def file_lock(lock_path):", "def file_lock(lock_path: str | Path) -> typing.Iterator[None]:")
content = content.replace("def init_mon_history_db(db_path) -> None:", "def init_mon_history_db(db_path: str | Path) -> None:")
content = content.replace("db_path,\n    lock_path,", "db_path: str | Path,\n    lock_path: str | Path,")
content = content.replace("db_path,\n    category: str,", "db_path: str | Path,\n    category: str,")
content = content.replace("def get_all_metrics_sql(db_path) -> Dict[str, Any]:", "def get_all_metrics_sql(db_path: str | Path) -> Dict[str, Any]:")
content = content.replace("def migrate_json_to_sqlite(json_path, db_path, lock_path) -> int:", "def migrate_json_to_sqlite(json_path: str | Path, db_path: str | Path, lock_path: str | Path) -> int:")
content = content.replace("    db_path = Path(db_path)", "    db_path = Path(str(db_path))")
content = content.replace("    lock_path = Path(lock_path)", "    lock_path = Path(str(lock_path))")
content = content.replace("    json_path = Path(json_path)", "    json_path = Path(str(json_path))")
content = content.replace("# type: ignore.*", "")

import_str = "import typing\n"
if "import typing" not in content:
    content = import_str + content

with open("system_logic/core/storage.py", "w") as f:
    f.write(content)
