import pikepdf
import pytest
from PySide6.QtWidgets import QApplication

from filetoolkit.cli import main as cli
from filetoolkit.core.app_files import settings_file
from filetoolkit.core.base import ToolkitError
from filetoolkit.operations.add_password import AddPassword
from filetoolkit.operations.remove_password import RemovePassword
from filetoolkit.ui.widgets import OptionsForm


def test_add_and_remove(make_pdf, page_widths):
    path = make_pdf("a.pdf", [100, 200])
    locked = AddPassword().execute([path], {"password": " pàss "}).outputs[0]
    assert locked.name == "a_protected.pdf"
    with pytest.raises(pikepdf.PasswordError):
        pikepdf.open(locked)
    with pikepdf.open(locked, password=" pàss ") as pdf:
        assert pdf.allow.modify_assembly

    unlocked = RemovePassword().execute([locked], {"password": " pàss "}).outputs[0]
    assert unlocked.name == "a_protected_unlocked.pdf"
    assert page_widths(unlocked) == [100, 200]


def test_mistakes(make_pdf, tmp_path):
    secret, plain = make_pdf("secret.pdf", [100], password="test"), make_pdf("plain.pdf", [100])
    with pytest.raises(ToolkitError, match="isn't the password"):
        RemovePassword().execute([secret], {"password": "wrong"})
    with pytest.raises(ToolkitError, match="Remove password first"):
        AddPassword().execute([secret], {"password": "new"})
    with pytest.raises(ToolkitError, match="required"):
        AddPassword().execute([plain], {"password": ""})
    assert sorted(path.name for path in tmp_path.iterdir()) == ["plain.pdf", "secret.pdf"]


@pytest.mark.filterwarnings("ignore:A password was provided")
def test_nothing_to_remove(make_pdf):
    with pytest.raises(ToolkitError, match="has no password"):
        RemovePassword().execute([make_pdf("plain.pdf", [100])], {"password": "test"})


def test_restrictions_need_their_own_password(make_pdf):
    path = make_pdf("a.pdf", [100])
    locked = path.with_name("locked.pdf")
    with pikepdf.open(path) as pdf:
        pdf.save(locked, encryption=pikepdf.Encryption(owner="owner", user=""))
    with pytest.raises(ToolkitError, match="already has restrictions"):
        AddPassword().execute([locked], {"password": "new"})
    with pytest.raises(ToolkitError, match="isn't the password"):
        RemovePassword().execute([locked], {"password": "wrong"})
    output = RemovePassword().execute([locked], {"password": "owner"}).outputs[0]
    with pikepdf.open(output) as pdf:
        assert not pdf.is_encrypted


def test_terminal_asks_for_the_password(make_pdf, monkeypatch, capsys):
    path = str(make_pdf("a.pdf", [100]))
    answers = iter(["one", "two", "one", "one"])
    monkeypatch.setattr(cli, "getpass", lambda prompt: next(answers))
    assert cli.main(["add-password", path]) == 1
    assert "different" in capsys.readouterr().err
    assert cli.main(["add-password", path]) == 0


def test_passwords_are_not_logged(make_pdf, caplog):
    caplog.set_level("INFO")
    AddPassword().execute([make_pdf("a.pdf", [100])], {"password": "hunter2"})
    assert "add-password" in caplog.text
    assert "hunter2" not in caplog.text


def test_passwords_are_not_in_the_settings(make_pdf):
    settings_file().write_text('{"operations": {"add-password": {"password": "hunter2"}}}')
    assert cli.main(["list"]) == 1


def test_window_keeps_spaces_in_passwords():
    app = QApplication.instance() or QApplication([])
    assert app
    form = OptionsForm(AddPassword())
    form.fields["password"].setText(" a ")
    assert form.values() == {"password": " a "}
