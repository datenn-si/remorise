"""The .env fields the launcher can edit.

Mirrors backend/app/config.py (the values and their ranges) and
docs/settings.md (the Japanese labels and grouping). The backend
stays the source of truth: a field added there belongs here too,
or the launcher would silently hide it.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class EnvField:
    key: str
    label: str
    group: str
    kind: str = "str"
    default: str = ""
    required: bool = False
    secret: bool = False
    minimum: float | None = None
    maximum: float | None = None
    exclusive_minimum: bool = False
    hint: str = ""


BASE = "基底層（接続とデータの場所）"
STARTUP = "起動まわり"
GENERATION = "運用層：生成"
CONTEXT = "運用層：文脈と要約"
JOBS = "運用層：ジョブ"
EMOTION = "運用層：感情"
MEMORY = "運用層：記憶処理"
FORGETTING = "運用層：記憶の忘却"
LIFECYCLE = "運用層：ライフサイクル"
SPRITE = "運用層：立ち絵モーション"

ENV_FIELDS: tuple[EnvField, ...] = (
    EnvField(
        "LLM_BASE_URL",
        "LLM 接続先 URL",
        BASE,
        required=True,
        hint="llama-server の URL（例: http://127.0.0.1:8080/v1）",
    ),
    EnvField(
        "LLM_API_KEY",
        "LLM API キー",
        BASE,
        secret=True,
        hint="llama-server 側に手動でキーを設定した場合のみ。通常は空欄",
    ),
    EnvField(
        "LLM_MODEL",
        "LLM モデル名",
        BASE,
        required=True,
        hint="接続テストで取得した候補から選べます",
    ),
    EnvField(
        "REMORISE_DATA_DIR",
        "データフォルダ",
        BASE,
        kind="path",
        hint="空欄ならドキュメントフォルダの Remorise フォルダ",
    ),
    EnvField(
        "DATABASE_URL",
        "データベース URL",
        BASE,
        secret=True,
        hint="通常は空欄。データベースを直接指定する場合のみ",
    ),
    EnvField(
        "REMORISE_DEV_HOST",
        "開発サーバーの待ち受けアドレス",
        STARTUP,
        default="127.0.0.1",
        hint="起動画面のホスト指定が優先されます",
    ),
    EnvField(
        "REMORISE_PROD_HOST",
        "本番サーバーの待ち受けアドレス",
        STARTUP,
        default="127.0.0.1",
        hint="起動画面のホスト指定が優先されます",
    ),
    EnvField(
        "REMORISE_CHARACTER_ID",
        "ユーザーキャラクター ID",
        STARTUP,
        hint="起動画面のキャラクター選択が優先されます",
    ),
    EnvField(
        "REMORISE_OFFICIAL_CHARACTER_ID",
        "公式キャラクター ID",
        STARTUP,
        hint="起動画面のキャラクター選択が優先されます",
    ),
    EnvField(
        "REMORISE_PROFILE",
        "データベースのプロファイル名",
        STARTUP,
        hint="半角英数字。起動画面の指定が優先されます",
    ),
    EnvField("LLM_MAX_TOKENS", "生成トークン上限", GENERATION, "int", "2048", minimum=1),
    EnvField(
        "LLM_TIMEOUT_SECONDS",
        "LLM のタイムアウト（秒）",
        GENERATION,
        "float",
        "300",
        minimum=0,
        exclusive_minimum=True,
    ),
    EnvField(
        "LLM_TEMPERATURE",
        "Temperature",
        GENERATION,
        "float",
        minimum=0.0,
        maximum=2.0,
        hint="空欄ならサーバー側の既定",
    ),
    EnvField(
        "LLM_FREQUENCY_PENALTY",
        "Frequency penalty",
        GENERATION,
        "float",
        minimum=-2.0,
        maximum=2.0,
        hint="空欄ならサーバー側の既定",
    ),
    EnvField(
        "LLM_PRESENCE_PENALTY",
        "Presence penalty",
        GENERATION,
        "float",
        minimum=-2.0,
        maximum=2.0,
        hint="空欄ならサーバー側の既定",
    ),
    EnvField(
        "LLM_REPEAT_PENALTY",
        "Repeat penalty",
        GENERATION,
        "float",
        minimum=0.0,
        exclusive_minimum=True,
        hint="空欄ならサーバー側の既定",
    ),
    EnvField("LLM_CONTEXT_SIZE", "文脈サイズ", GENERATION, "int", "16384", minimum=1),
    EnvField(
        "CONTEXT_SUMMARY_RATIO",
        "要約を開始する比率",
        CONTEXT,
        "float",
        "0.75",
        minimum=0.0,
        maximum=1.0,
    ),
    EnvField(
        "CONTEXT_TARGET_RATIO",
        "要約後の目標比率",
        CONTEXT,
        "float",
        "0.55",
        minimum=0.0,
        maximum=1.0,
        hint="要約を開始する比率より小さくする必要があります",
    ),
    EnvField(
        "SUMMARY_PROTECTED_MESSAGES",
        "保護する直近メッセージ数",
        CONTEXT,
        "int",
        "20",
        minimum=0,
    ),
    EnvField("JOB_MAX_ATTEMPTS", "ジョブの最大試行回数", JOBS, "int", "3", minimum=1),
    EnvField(
        "JOB_POLL_INTERVAL_SECONDS",
        "ジョブの確認間隔（秒）",
        JOBS,
        "float",
        "5",
        minimum=0,
        exclusive_minimum=True,
    ),
    EnvField("EMOTION_HALF_LIFE_MINUTES", "感情の半減期（分）", EMOTION, "int", "30", minimum=1),
    EnvField("AFFINITY_MIN", "好感度の下限", EMOTION, "int", "0", minimum=0, maximum=200),
    EnvField("AFFINITY_MAX", "好感度の上限", EMOTION, "int", "200", minimum=0, maximum=200),
    EnvField(
        "AFFINITY_DELTA_LIMIT",
        "好感度の1回あたりの変化上限",
        EMOTION,
        "int",
        "5",
        minimum=0,
        maximum=5,
    ),
    EnvField(
        "MEMORY_AGENT_MAX_CALLS",
        "記憶処理の呼び出し上限",
        MEMORY,
        "int",
        "8",
        minimum=1,
        maximum=32,
    ),
    EnvField(
        "MEMORY_AGENT_TIMEOUT_SECONDS",
        "記憶処理のタイムアウト（秒）",
        MEMORY,
        "float",
        "60",
        minimum=0,
        exclusive_minimum=True,
    ),
    EnvField(
        "MEMORY_HANDOVER_LIMIT",
        "受け渡す記憶の件数上限",
        MEMORY,
        "int",
        "5",
        minimum=1,
        maximum=50,
    ),
    EnvField(
        "MEMORY_HANDOVER_TOKEN_BUDGET",
        "受け渡す記憶のトークン予算",
        MEMORY,
        "int",
        "1500",
        minimum=100,
    ),
    EnvField(
        "MEMORY_RESIDENT_MAX_ITEMS",
        "常駐集合の件数上限",
        MEMORY,
        "int",
        "20",
        minimum=1,
        maximum=200,
    ),
    EnvField(
        "MEMORY_SIMILARITY_THRESHOLD",
        "内容類似の照合しきい値",
        MEMORY,
        "float",
        "0.8",
        minimum=0.0,
        maximum=1.0,
        exclusive_minimum=True,
    ),
    EnvField("MEMORY_DECAY_ENABLED", "忘却を有効にする", FORGETTING, "bool", "true"),
    EnvField(
        "MEMORY_DECAY_THRESHOLD",
        "忘却する保持スコアのしきい値",
        FORGETTING,
        "float",
        "0.2",
        minimum=0.0,
        maximum=1.0,
        exclusive_minimum=True,
    ),
    EnvField(
        "MEMORY_HALF_LIFE_EVENT_DAYS",
        "半減期（出来事・日）",
        FORGETTING,
        "float",
        "30",
        minimum=0,
        exclusive_minimum=True,
    ),
    EnvField(
        "MEMORY_HALF_LIFE_STATE_DAYS",
        "半減期（状態・日）",
        FORGETTING,
        "float",
        "365",
        minimum=0,
        exclusive_minimum=True,
    ),
    EnvField(
        "MEMORY_REACTIVATION_FACTOR",
        "想起ごとの半減期の倍率",
        FORGETTING,
        "float",
        "1.5",
        minimum=1.0,
    ),
    EnvField(
        "MEMORY_REACTIVATION_MAX_MULTIPLIER",
        "半減期の倍率の上限",
        FORGETTING,
        "float",
        "10",
        minimum=1.0,
    ),
    EnvField(
        "ARCHIVE_RETENTION_DAYS",
        "アーカイブの自動物理削除までの日数",
        LIFECYCLE,
        "int",
        "0",
        minimum=0,
        hint="0 は自動削除なし",
    ),
    EnvField("RAW_LOG_RETENTION_DAYS", "LLM 生ログの保持日数", LIFECYCLE, "int", "30", minimum=0),
    EnvField("SPRITE_MOTION_ENABLED", "モーションを有効にする", SPRITE, "bool", "true"),
    EnvField(
        "SPRITE_MOTION_AMPLITUDE",
        "動きの大きさ",
        SPRITE,
        "float",
        "1.0",
        minimum=0.0,
        maximum=2.0,
    ),
    EnvField(
        "SPRITE_MOTION_SPEED",
        "速さ",
        SPRITE,
        "float",
        "1.0",
        minimum=0.1,
        maximum=3.0,
    ),
    EnvField(
        "SPRITE_MOTION_OVERSCAN",
        "オーバースキャン",
        SPRITE,
        "float",
        "1.06",
        minimum=1.0,
        maximum=1.5,
    ),
)

FIELD_BY_KEY = {field.key: field for field in ENV_FIELDS}


def validate_value(field: EnvField, value: str) -> str | None:
    """An error message for a value the backend would reject, else None.

    Empty means unset, which is only an error for required fields.
    """
    value = value.strip()
    if not value:
        return f"{field.label}（{field.key}）は必須です" if field.required else None
    if field.kind == "bool":
        if value.lower() not in ("true", "false", "1", "0", "yes", "no", "on", "off"):
            return f"{field.label}（{field.key}）は true / false で指定してください"
        return None
    if field.kind in ("int", "float"):
        try:
            number = int(value) if field.kind == "int" else float(value)
        except ValueError:
            kind_label = "整数" if field.kind == "int" else "数値"
            return f"{field.label}（{field.key}）は{kind_label}で指定してください"
        if field.minimum is not None:
            if field.exclusive_minimum and number <= field.minimum:
                return f"{field.label}（{field.key}）は {field.minimum:g} より大きくしてください"
            if not field.exclusive_minimum and number < field.minimum:
                return f"{field.label}（{field.key}）は {field.minimum:g} 以上にしてください"
        if field.maximum is not None and number > field.maximum:
            return f"{field.label}（{field.key}）は {field.maximum:g} 以下にしてください"
    return None
