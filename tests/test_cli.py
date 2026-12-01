from pytest import CaptureFixture

import github_profile


def test_main_outputs_greeting(capsys: CaptureFixture[str]) -> None:
    """Verify the default CLI entry point outputs the expected greeting."""
    github_profile.main()

    captured = capsys.readouterr()
    assert captured.out.strip() == "Hello from github-profile!"
