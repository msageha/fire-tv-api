import os
import re
import tempfile
from pathlib import Path

from firetv.errors import TokenStoreError

# token は、空白を含まない印字できる ASCII とみなす。改行などヘッダに載せられない文字を送ると、HTTP の実装が、
# 値を文言に含む例外を投げる。
_TOKEN = re.compile(r"[\x21-\x7e]+")


def is_token(text: str) -> bool:
    """token として、要求のヘッダに載せて送れる値か。"""
    return _TOKEN.fullmatch(text) is not None


class TokenStore:
    """
    ペアリングで Fire TV が発行した token を、1 つのファイルに保存する。

    Raises:
        TokenStoreError: 保存先のディレクトリに書き込めないとき。PIN を受け付けさせた後に保存できないと分かっても
            token を失うだけなので、作った時点で確かめる。
    """

    def __init__(self, path: Path) -> None:
        if not os.access(path.parent, os.W_OK | os.X_OK):
            raise TokenStoreError(f"cannot write to the token directory: {path.parent}")
        self._path = path

    def load(self) -> str | None:
        """
        保存した token を返す。まだ無ければ None を返す。

        Raises:
            TokenStoreError: ファイルの中身が token でないとき。
        """
        try:
            # 文字として読めない中身も、下の検査で拒む。
            token = self._path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return None
        if not is_token(token):
            raise TokenStoreError(
                f"{self._path} does not contain a token: delete it and pair again"
            )
        return token

    def save(self, token: str) -> None:
        # 書きかけのファイルを次の起動で読まないよう、一時ファイルから置き換える。mkstemp は所有者だけが読める権限で作る。
        fd, temporary = tempfile.mkstemp(dir=self._path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                file.write(token)
            Path(temporary).replace(self._path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
