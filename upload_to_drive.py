#!/usr/bin/env python3
"""ローカルファイルを Google Drive（マイドライブ直下）へアップロードするスクリプト。"""

from __future__ import annotations

import argparse
import mimetypes
import os
import sys
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

# このスコープを変更した場合は、既存の token.json を削除して再認証してください。
SCOPES = ["https://www.googleapis.com/auth/drive.file"]

SCRIPT_DIR = Path(__file__).resolve().parent
CREDENTIALS_PATH = SCRIPT_DIR / "credentials.json"
TOKEN_PATH = SCRIPT_DIR / "token.json"


def authenticate() -> Credentials:
    """OAuth 2.0 で認証し、有効な認証情報を返す。"""
    if not CREDENTIALS_PATH.is_file():
        raise FileNotFoundError(
            "credentials.json が見つかりません。"
            f" Google Cloud で作成した OAuth クライアントの JSON を "
            f"{CREDENTIALS_PATH} に配置してください。"
        )

    creds: Credentials | None = None

    if TOKEN_PATH.is_file():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as exc:  # noqa: BLE001 - 原因を日本語で伝えるため
                raise RuntimeError(
                    "アクセストークンの更新に失敗しました。"
                    " token.json を削除してから再実行し、"
                    "ブラウザで再認証してください。"
                    f" 詳細: {exc}"
                ) from exc
        else:
            try:
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(CREDENTIALS_PATH), SCOPES
                )
                creds = flow.run_local_server(port=0)
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    "Google アカウントの認証に失敗しました。"
                    " credentials.json が正しいか、"
                    "ブラウザでのログイン・許可が完了したかを確認してください。"
                    f" 詳細: {exc}"
                ) from exc

        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")

    return creds


def upload_file(service, local_path: Path) -> dict:
    """指定ファイルをマイドライブ直下へアップロードし、結果のメタデータを返す。"""
    mime_type, _ = mimetypes.guess_type(str(local_path))
    if mime_type is None:
        mime_type = "application/octet-stream"

    file_metadata = {"name": local_path.name}
    media = MediaFileUpload(str(local_path), mimetype=mime_type, resumable=True)

    return (
        service.files()
        .create(body=file_metadata, media_body=media, fields="id, name")
        .execute()
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="ローカルファイルを Google ドライブのマイドライブ直下へアップロードします。"
    )
    parser.add_argument(
        "file_path",
        help="アップロードするローカルファイルのパス",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    local_path = Path(args.file_path).expanduser()

    if not local_path.exists():
        print(f"エラー: 指定されたファイルが見つかりません: {args.file_path}", file=sys.stderr)
        return 1

    if not local_path.is_file():
        print(
            f"エラー: 指定されたパスはファイルではありません: {args.file_path}",
            file=sys.stderr,
        )
        return 1

    try:
        creds = authenticate()
    except FileNotFoundError as exc:
        print(f"エラー: {exc}", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"エラー: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"エラー: 認証処理中に予期しない問題が発生しました。詳細: {exc}", file=sys.stderr)
        return 1

    try:
        service = build("drive", "v3", credentials=creds)
        uploaded = upload_file(service, local_path)
    except HttpError as exc:
        print(
            "エラー: Google Drive へのアップロードに失敗しました。"
            f" ステータス: {exc.resp.status} / 詳細: {exc}",
            file=sys.stderr,
        )
        return 1
    except OSError as exc:
        print(f"エラー: ローカルファイルの読み込みに失敗しました。詳細: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(
            f"エラー: アップロード処理中に予期しない問題が発生しました。詳細: {exc}",
            file=sys.stderr,
        )
        return 1

    print("アップロード成功")
    print(f"ファイル名: {uploaded.get('name')}")
    print(f"ファイルID: {uploaded.get('id')}")
    return 0


if __name__ == "__main__":
    # 認証情報の中身を誤って出力しないよう、環境変数による詳細ログは既定で無効。
    os.environ.setdefault("GOOGLE_API_USE_CLIENT_CERTIFICATE", "false")
    sys.exit(main())
