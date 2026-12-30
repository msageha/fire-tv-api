class FireTvError(Exception):
    """Fire TV の操作に失敗したときの基底例外。Fire TV がエラーや想定外の応答を返したときは、この型のまま投げる。"""


class FireTvConnectionError(FireTvError):
    """Fire TV に到達できない・期限までに応答が無い。送った後に途切れたときは、操作が実行されたか分からない。"""


class FireTvNotPairedError(FireTvError):
    """ペアリングしていないか、Fire TV が保存した token を受け付けない。"""


class FireTvPinRejectedError(FireTvError):
    """Fire TV が PIN を受け付けなかった。"""


class FireTvKeyboardClosedError(FireTvError):
    """テレビの画面に、文字を入れられる入力欄が開いていない。"""


class FireTvUnsupportedLinkError(FireTvError):
    """開き方を知らない URL。"""


class TokenStoreError(Exception):
    """token の保存先を使えない。"""
