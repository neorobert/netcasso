def pytest_addoption(parser):
    parser.addoption(
        "--update-golden",
        action="store_true",
        help="rewrite tests/golden/ from fresh renders (only for an intended, explained change)",
    )


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "seeds: renders compared across PYTHONHASHSEED values in subprocesses (slow; CI runs it "
        "on Linux 3.10 and 3.14 only)",
    )
