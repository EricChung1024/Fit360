import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 企業資料（8 份檔案）不納入版控；放在 FIT360_DATA 指定的資料夾，或專案旁的 data/
DATA = Path(os.environ.get("FIT360_DATA", Path(__file__).resolve().parents[1] / "data"))


@pytest.fixture(scope="session")
def real():
    from fit360 import clean, localfiles, settings
    if not (DATA / "會員名冊.csv").exists():
        pytest.skip("沒有企業資料檔（設定 FIT360_DATA）")
    files = localfiles.read_dir(DATA)
    return {"files": files, "ds": clean.build_dataset(files), "cfg": settings.load()}
