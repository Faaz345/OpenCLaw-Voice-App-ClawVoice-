# Local override for PyInstaller's contributed webrtcvad hook.
# Some wheel variants do not expose importlib metadata under the exact
# "webrtcvad" distribution name, so copy_metadata() fails.
# We keep this hook minimal and let module discovery include the extension.
hiddenimports = ['webrtcvad']
datas = []
