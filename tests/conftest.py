import pytest

from wasl.synthetic import build_city, write_contract_files


@pytest.fixture(scope="session")
def city():
    # Session scope: built once for the whole test run (it's read-only data).
    return build_city()


@pytest.fixture(scope="session")
def contract_dir(city, tmp_path_factory):
    # Write the synthetic city as real contract files, so tests go through the loader.
    d = tmp_path_factory.mktemp("processed")
    write_contract_files(city, d)
    return d
