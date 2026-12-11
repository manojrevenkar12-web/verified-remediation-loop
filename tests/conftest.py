from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def world():
    return yaml.safe_load((ROOT / "configs/world.yml").read_text())


@pytest.fixture(scope="session")
def cfg():
    return yaml.safe_load((ROOT / "configs/platform.yml").read_text())


@pytest.fixture(scope="session")
def dev(world):
    from vrl.world.incidents import week_incidents

    return [i for wk in range(4) for i in week_incidents(world, "dev", wk)]


def first(dev, **kw):
    return next(i for i in dev if all((getattr(i, k) is not None) if v is True else getattr(i, k) == v for k, v in kw.items()))
