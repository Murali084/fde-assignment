import importlib.util
import shutil
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

@pytest.fixture(params=[1,2])
def api(request, tmp_path):
    n = request.param
    folder = Path(__file__).resolve().parents[1] / f'activity_{n}'
    spec = importlib.util.spec_from_file_location(f'activity_{n}_main', folder/'main.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.FILE_PATH = tmp_path / module.FILENAME
    shutil.copy(folder/module.FILENAME, module.FILE_PATH)
    return n, module, TestClient
