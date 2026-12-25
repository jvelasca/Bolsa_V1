from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Entornos no productivos (allowlist). Cualquier otro nombre exige fail-closed prod.
NON_PRODUCTION_ENVIRONMENTS = frozenset(
    {"dev", "development", "test", "testing", "local", "staging"}
)


def is_production_environment(environment: str) -> bool:
    return environment.strip().lower() not in NON_PRODUCTION_ENVIRONMENTS


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # F2·6: credentials de BD no van hardcodeadas en el código. Si no llega
    # `DATABASE_URL`, se compone desde DB_HOST/DB_PORT/DB_USER/DB_PASSWORD/DB_NAME
    # (mismos defaults de docker-compose.yml). En local el .env provee DATABASE_URL.
    database_url: str | None = Field(default=None, validation_alias="DATABASE_URL")
    db_host: str = Field(default="localhost", validation_alias="DB_HOST")
    db_port: int = Field(default=5432, validation_alias="DB_PORT")
    db_user: str = Field(default="bolsa", validation_alias="DB_USER")
    db_password: str = Field(default="", validation_alias="DB_PASSWORD")
    db_name: str = Field(default="bolsa_v1", validation_alias="DB_NAME")
    # Tope de conexión a la BD, en segundos. Sin él, un host inalcanzable agota el SYN
    # del sistema (~130 s en Windows cuando el puerto cae en un rango reservado, caso en
    # el que NO llega ni un ECONNREFUSED) y el arranque, /health o /readiness se quedan
    # colgados en lugar de fallar rápido. <= 0 restaura el comportamiento sin tope.
    db_connect_timeout_seconds: int = Field(
        default=10, validation_alias="DB_CONNECT_TIMEOUT_SECONDS"
    )
    redis_url: str = "redis://localhost:6379/0"
    cors_origin: str = "http://localhost:5173"
    # F-SEG-3: hosts/proxies de confianza que pueden añadir `X-Forwarded-For`.
    # Coma-separados; si se deja vacío (default) el rate-limit ignora el header y usa
    # `client.host` (comportamiento dev/local sin proxy, evita spoofing).
    trusted_proxies: str = Field(default="", validation_alias="TRUSTED_PROXIES")
    api_host: str = "0.0.0.0"
    api_port: int = Field(default=8000, validation_alias="API_PYTHON_PORT")
    xtb_bridge_url: str | None = Field(default=None, validation_alias="XTB_BRIDGE_URL")
    # Sonda real de proveedores al arrancar (Configuración → Sync / proveedores y la
    # barra de estado del terminal la leen). Se puede apagar en entornos sin red
    # (tests herméticos, migraciones offline): sin sonda, el estado es «sin verificar».
    provider_health_probe_on_startup: bool = Field(
        default=True, validation_alias="PROVIDER_HEALTH_PROBE_ON_STARTUP"
    )
    app_password: str | None = Field(default=None, validation_alias="APP_PASSWORD")
    # R12-AUTH fase 1: id de propietario single-tenant (no JWT, no tabla users).
    # Se estampa en altas nuevas de cuenta y se usa como request.state.principal.
    app_owner_id: str = Field(default="app", validation_alias="APP_OWNER_ID")
    # F2·6: sin secreto hardcodeado. Vacío por defecto; si se activa APP_PASSWORD
    # se exige un APP_AUTH_SECRET real (ver validator más abajo).
    app_auth_secret: str = Field(default="", validation_alias="APP_AUTH_SECRET")
    # TTL de sesión de la cookie HttpOnly stateless (ver bolsa_api.auth.session).
    # 1 día por defecto; 0 o negativo desactiva los Set-Cookie de sesión.
    app_auth_ttl_seconds: int = Field(default=86400, validation_alias="APP_AUTH_TTL_SECONDS")
    # R12-AUTH F5: clave HS256 dedicada; fallback APP_AUTH_SECRET en transición C.2.
    jwt_signing_key: str = Field(default="", validation_alias="JWT_SIGNING_KEY")
    # Bootstrap admin one-shot (ADR-027 C.1): login y password opcionales.
    app_bootstrap_login: str = Field(default="app", validation_alias="APP_BOOTSTRAP_LOGIN")
    app_bootstrap_password: str | None = Field(
        default=None, validation_alias="APP_BOOTSTRAP_PASSWORD"
    )
    environment: str = "development"
    scan_queue_backend: str = Field(default="postgres", validation_alias="SCAN_QUEUE_BACKEND")
    #: DS-1 (auditoría 2.88.179) — caducidad del LEASE de un job ``processing``. ``claim_next``
    #: no tiene latido: un proceso que cae tras reclamar deja el job ``processing`` para
    #: siempre, y ese estado bloquea el dedupe diario del descubrimiento. Pasado este umbral
    #: (edad de ``updated_at``) el job se considera huérfano y se reencola o se marca fallido.
    scan_job_processing_stale_seconds: float = Field(
        default=3600.0, validation_alias="SCAN_JOB_PROCESSING_STALE_SECONDS"
    )
    #: Tope de resurrecciones de un mismo job: superado se declara ``failed`` (no se cicla).
    scan_job_processing_max_reaps: int = Field(
        default=3, validation_alias="SCAN_JOB_PROCESSING_MAX_REAPS"
    )
    #: Cadencia del vigía de la cola (antes solo se miraba UNA vez, al arrancar el scheduler).
    scan_queue_health_interval_seconds: float = Field(
        default=300.0, validation_alias="SCAN_QUEUE_HEALTH_INTERVAL_SECONDS"
    )
    alert_webhook_timeout_seconds: float = Field(
        default=10.0,
        validation_alias="ALERT_WEBHOOK_TIMEOUT_SECONDS",
    )
    #: v111 — anti-SSRF: exigir HTTPS (por defecto), allowlist de hosts y tope de respuesta.
    alert_webhook_allow_http: bool = Field(
        default=False, validation_alias="ALERT_WEBHOOK_ALLOW_HTTP"
    )
    alert_webhook_allowed_hosts: str | None = Field(
        default=None, validation_alias="ALERT_WEBHOOK_ALLOWED_HOSTS"
    )
    alert_webhook_max_response_bytes: int = Field(
        default=65536, validation_alias="ALERT_WEBHOOK_MAX_RESPONSE_BYTES"
    )
    #: v111 — OUTBOX de entregas: presupuesto de reintentos, lease y backoff base.
    alert_delivery_max_attempts: int = Field(
        default=5, validation_alias="ALERT_DELIVERY_MAX_ATTEMPTS"
    )
    alert_delivery_lease_seconds: float = Field(
        default=120.0, validation_alias="ALERT_DELIVERY_LEASE_SECONDS"
    )
    alert_delivery_base_backoff_seconds: float = Field(
        default=30.0, validation_alias="ALERT_DELIVERY_BASE_BACKOFF_SECONDS"
    )
    #: v2.88.137 (AUDITORIA3) — worker periódico del OUTBOX de alertas (reintentos garantizados).
    alert_delivery_worker_interval_seconds: float = Field(
        default=15.0, validation_alias="ALERT_DELIVERY_WORKER_INTERVAL_SECONDS"
    )
    signal_alert_eval_interval_seconds: float = Field(
        default=20.0,
        validation_alias="SIGNAL_ALERT_EVAL_INTERVAL_SECONDS",
    )
    # v2.88.140 — vigía diario de la ventana PAPER (alerta de "día perdido"), ON por defecto.
    # Evalúa una vez al día (laborable) tras la hora del run-day y avisa si el día no se
    # ejecutó (no consta en el ledger) o quedó en HARD_ERROR. Nunca toca la ventana.
    window_day_watch_enabled: bool = Field(
        default=True, validation_alias="WINDOW_DAY_WATCH_ENABLED"
    )
    window_day_watch_hour: int = Field(default=20, validation_alias="WINDOW_DAY_WATCH_HOUR")
    window_day_watch_minute: int = Field(
        default=0, validation_alias="WINDOW_DAY_WATCH_MINUTE"
    )
    window_day_watch_email_to: str | None = Field(
        default=None, validation_alias="WINDOW_DAY_WATCH_EMAIL_TO"
    )
    # v2.88.142 — «vigía 2.0»: arrastre de días laborables ANTERIORES sin fila en el ledger
    # (equipo apagado / stack caído). 0 lo desactiva; no alerta del pasado anterior a la
    # primera fila del ledger (baseline).
    window_day_watch_lookback_days: int = Field(
        default=7, validation_alias="WINDOW_DAY_WATCH_LOOKBACK_DAYS"
    )
    scan_arq_max_jobs: int = Field(default=4, validation_alias="SCAN_ARQ_MAX_JOBS")
    scan_arq_job_timeout_seconds: int = Field(
        default=600,
        validation_alias="SCAN_ARQ_JOB_TIMEOUT_SECONDS",
    )
    smtp_host: str | None = Field(default=None, validation_alias="SMTP_HOST")
    smtp_port: int = Field(default=587, validation_alias="SMTP_PORT")
    smtp_user: str | None = Field(default=None, validation_alias="SMTP_USER")
    smtp_password: str | None = Field(default=None, validation_alias="SMTP_PASSWORD")
    smtp_from: str | None = Field(default=None, validation_alias="SMTP_FROM")
    tracker_schedule_enabled: bool = Field(default=True, validation_alias="TRACKER_SCHEDULE_ENABLED")
    tracker_schedule_interval_seconds: float = Field(
        default=60.0,
        validation_alias="TRACKER_SCHEDULE_INTERVAL_SECONDS",
    )
    # FA weekly pipeline (Screener → whitelist → Paper D). Off-by-default.
    fa_weekly_cron_enabled: bool = Field(default=False, validation_alias="FA_WEEKLY_CRON_ENABLED")
    fa_weekly_cron_interval_seconds: float = Field(
        default=900.0,
        validation_alias="FA_WEEKLY_CRON_INTERVAL_SECONDS",
    )
    fa_weekly_universe_list_id: str | None = Field(
        default=None, validation_alias="FA_WEEKLY_UNIVERSE_LIST_ID"
    )
    fa_weekly_whitelist_list_id: str | None = Field(
        default=None, validation_alias="FA_WEEKLY_WHITELIST_LIST_ID"
    )
    fa_weekly_execution_policy_id: str | None = Field(
        default=None, validation_alias="FA_WEEKLY_EXECUTION_POLICY_ID"
    )
    fa_weekly_execute: bool = Field(default=False, validation_alias="FA_WEEKLY_EXECUTE")
    fa_weekly_min_score_display_100: int = Field(
        default=55, validation_alias="FA_WEEKLY_MIN_SCORE_DISPLAY_100"
    )
    fa_weekly_max_candidates: int = Field(default=25, validation_alias="FA_WEEKLY_MAX_CANDIDATES")
    fa_weekly_max_results: int = Field(default=100, validation_alias="FA_WEEKLY_MAX_RESULTS")
    fa_weekly_weekday: int = Field(default=4, validation_alias="FA_WEEKLY_WEEKDAY")
    fa_weekly_hour: int = Field(default=18, validation_alias="FA_WEEKLY_HOUR")
    fa_weekly_max_trailing_pe: float = Field(
        default=25.0, validation_alias="FA_WEEKLY_MAX_TRAILING_PE"
    )
    fa_weekly_min_roe: float = Field(default=0.10, validation_alias="FA_WEEKLY_MIN_ROE")
    fa_weekly_min_piotroski: float = Field(default=6.0, validation_alias="FA_WEEKLY_MIN_PIOTROSKI")
    fa_weekly_use_sector_bands: bool = Field(
        default=True, validation_alias="FA_WEEKLY_USE_SECTOR_BANDS"
    )
    fa_weekly_gate_json: str | None = Field(default=None, validation_alias="FA_WEEKLY_GATE_JSON")
    feature_cache_backend: str = Field(default="memory", validation_alias="FEATURE_CACHE_BACKEND")
    feature_cache_ttl_seconds: float = Field(
        default=3600.0,
        validation_alias="FEATURE_CACHE_TTL_SECONDS",
    )
    feature_cache_max_entries: int = Field(
        default=512,
        validation_alias="FEATURE_CACHE_MAX_ENTRIES",
    )
    # Q3.4 — CORE-R cron servidor (re-encola desde reports BD). Off-by-default.
    core_r_cron_enabled: bool = Field(
        default=False, validation_alias="CORE_R_CRON_ENABLED"
    )
    core_r_cron_interval_seconds: float = Field(
        default=300.0, validation_alias="CORE_R_CRON_INTERVAL_SECONDS"
    )
    # Frente B (protocolo longitudinal PAPER) — captura periódica de la foto durable de
    # evidencia PAPER en el spine (``auto_paper_evidence_snapshot``, idempotente por
    # ``(cuenta, día)``). Off-by-default: encenderlo en la ventana PAPER como política de
    # operación; con el flag OFF el worker es no-op y ``Δ motor = 0``.
    paper_evidence_snapshot_enabled: bool = Field(
        default=False, validation_alias="PAPER_EVIDENCE_SNAPSHOT_ENABLED"
    )
    paper_evidence_snapshot_interval_seconds: float = Field(
        default=3600.0, validation_alias="PAPER_EVIDENCE_SNAPSHOT_INTERVAL_SECONDS"
    )
    # R-10 F4b — job periódico de custodia (mueve ApplyCustodyFees del GET al
    # scheduler). On-by-default: reemplaza el side-effect que hoy hace el GET.
    custody_job_enabled: bool = Field(
        default=True, validation_alias="CUSTODY_JOB_ENABLED"
    )
    custody_job_interval_seconds: float = Field(
        default=300.0, validation_alias="CUSTODY_JOB_INTERVAL_SECONDS"
    )
    # Q3.5 — cost model v2 (volume-aware). Off by default; does not change Lab/paper tips.
    cost_model_v2_enabled: bool = Field(
        default=False, validation_alias="COST_MODEL_V2_ENABLED"
    )
    cost_model_v2_illiquid_extra_bps: int = Field(
        default=8, validation_alias="COST_MODEL_V2_ILLIQUID_EXTRA_BPS"
    )
    cost_model_v2_volume_ratio_illiquid: float = Field(
        default=0.35, validation_alias="COST_MODEL_V2_VOLUME_RATIO_ILLIQUID"
    )
    # OR-RE — kill switch global aperturas automáticas (Risk Engine).
    risk_kill_switch: bool = Field(
        default=False, validation_alias="RISK_KILL_SWITCH"
    )
    # VS-1 — venue Paper | Live (default paper; live = XTB bridge).
    broker_venue: str = Field(default="paper", validation_alias="BROKER_VENUE")
    # A-07 — ruta (fichero o directorio) de manifiestos versionados de calendario
    # de mercado. Sin manifiesto real cargado las rutas de producción fallan cerradas.
    market_calendar_manifests_dir: str | None = Field(
        default="config/market-calendars",
        validation_alias="MARKET_CALENDAR_MANIFESTS_DIR",
    )
    # A-07 — opt-in EXPLÍCITO solo para compatibilidad local/dev: permite que las
    # rutas operativas (gate manual, contexto operacional, scan, workers AUTO ya
    # existentes) usen el calendario legado cuando no hay manifiesto provisionado.
    # Default ``False`` ⇒ producción sigue fail-closed. Las lecturas de
    # visualización (listas/catálogo/búsqueda) degradan frescura a ``unknown`` sin
    # depender de este flag.
    market_calendar_allow_legacy: bool = Field(
        default=False, validation_alias="MARKET_CALENDAR_ALLOW_LEGACY"
    )
    # D2 — batch EOD dictámenes Estudio. ON por defecto desde v2.89 (opt-out con
    # ``ESTUDIO_EOD_OPINION_ENABLED=false``); una vez al día encola el job ``estudio_daily``.
    estudio_eod_opinion_enabled: bool = Field(
        default=True, validation_alias="ESTUDIO_EOD_OPINION_ENABLED"
    )
    estudio_eod_opinion_interval_seconds: float = Field(
        default=3600.0, validation_alias="ESTUDIO_EOD_OPINION_INTERVAL_SECONDS"
    )
    # v2.89 — cola durable de trabajos operativos AUTO (``auto_ops_jobs``).
    auto_ops_job_worker_enabled: bool = Field(
        default=True, validation_alias="AUTO_OPS_JOB_WORKER_ENABLED"
    )
    auto_ops_job_interval_seconds: float = Field(
        default=3.0, validation_alias="AUTO_OPS_JOB_INTERVAL_SECONDS"
    )
    #: Segundos sin latido tras los que un job ``running`` se considera abandonado.
    auto_ops_job_stale_seconds: float = Field(
        default=900.0, validation_alias="AUTO_OPS_JOB_STALE_SECONDS"
    )
    #: H-145-5 — tope de intentos. Un job que agota el tope se cierra ``failed`` con
    #: ``max_attempts_exceeded:<n>``: no se reclama para siempre ni se pierde en silencio.
    auto_ops_job_max_attempts: int = Field(
        default=5, ge=1, validation_alias="AUTO_OPS_JOB_MAX_ATTEMPTS"
    )
    #: Timeout del subproceso de replay DÍA-D (segundos).
    auto_ops_dia_d_timeout_seconds: float = Field(
        default=1800.0, validation_alias="AUTO_OPS_DIA_D_TIMEOUT_SECONDS"
    )
    #: ADR-056 S3 — worker de runs Sim Walk. OFF por defecto.
    #: Control INDEPENDIENTE de los workers AUTO/PAPER: habilitar este flag solo
    #: desencola runs de simulación DÍA-D por valor y no autoriza ejecución real
    #: (``activationAllowed=false`` se mantiene).
    dia_d_sim_run_worker_enabled: bool = Field(
        default=False, validation_alias="DIA_D_SIM_RUN_WORKER_ENABLED"
    )
    dia_d_sim_run_interval_seconds: float = Field(
        default=3.0, validation_alias="DIA_D_SIM_RUN_INTERVAL_SECONDS"
    )
    dia_d_sim_run_stale_seconds: float = Field(
        default=900.0, validation_alias="DIA_D_SIM_RUN_STALE_SECONDS"
    )
    dia_d_sim_run_max_attempts: int = Field(
        default=5, ge=1, validation_alias="DIA_D_SIM_RUN_MAX_ATTEMPTS"
    )
    #: ADR-049 — encolado diario del DÍA-D **as-run**. OFF por defecto: el método es de
    #: investigación y no debe añadir trabajo a un despliegue que no lo haya pedido.
    dia_d_as_run_scheduled: bool = Field(
        default=False, validation_alias="DIA_D_AS_RUN_SCHEDULED"
    )
    #: Cadencia de comprobación del cron as-run (segundos). El dedupe durable manda.
    dia_d_as_run_interval_seconds: float = Field(
        default=3600.0, validation_alias="DIA_D_AS_RUN_INTERVAL_SECONDS"
    )
    #: Días hacia atrás para elegir el día D que rejuega el cron (1 = ayer UTC).
    dia_d_as_run_lookback_days: int = Field(
        default=1, ge=1, validation_alias="DIA_D_AS_RUN_LOOKBACK_DAYS"
    )
    #: ADR-050 — verificación PERIÓDICA de estrategia (épocas no solapadas + ventana móvil).
    #: OFF por defecto, como el as-run: es investigación y no debe añadir trabajo sola.
    strategy_verification_enabled: bool = Field(
        default=False, validation_alias="STRATEGY_VERIFICATION_ENABLED"
    )
    #: Paso entre anclas de época: ``(D_k, D_{k+1}]``. 30 días ⇒ la cohorte de 12 muestras
    #: tarda ~12 meses. Bajarlo acelera la muestra y aumenta el solape de posiciones abiertas.
    strategy_verification_every_days: int = Field(
        default=30, ge=1, validation_alias="STRATEGY_VERIFICATION_EVERY_DAYS"
    )
    #: Ventana móvil diaria para el HISTORIAL (nunca decide: se marca ``overlapping``).
    strategy_verification_rolling_enabled: bool = Field(
        default=True, validation_alias="STRATEGY_VERIFICATION_ROLLING_ENABLED"
    )
    strategy_verification_rolling_lookback_days: int = Field(
        default=1,
        ge=1,
        validation_alias="STRATEGY_VERIFICATION_ROLLING_LOOKBACK_DAYS",
    )
    #: Cadencia de comprobación del planificador (segundos). El dedupe durable manda.
    strategy_verification_interval_seconds: float = Field(
        default=3600.0, validation_alias="STRATEGY_VERIFICATION_INTERVAL_SECONDS"
    )
    # V1.19 — Opportunity daily scan (opt-in). Off-by-default; never execute.
    opportunity_daily_scan_enabled: bool = Field(
        default=False, validation_alias="OPPORTUNITY_DAILY_SCAN_ENABLED"
    )
    opportunity_daily_scan_interval_seconds: float = Field(
        default=86400.0,
        validation_alias="OPPORTUNITY_DAILY_SCAN_INTERVAL_SECONDS",
    )
    #: DS-1 — cadencia de REEVALUACIÓN del descubrimiento del día. Con el default de
    #: ``interval`` (24 h) un fallo dentro del mismo día no se reintentaba hasta el día UTC
    #: siguiente; el dedupe durable sigue siendo el gate real, así que estos ticks extra solo
    #: detectan huecos y reintentan como mucho una vez por tick.
    opportunity_daily_scan_retry_interval_seconds: float = Field(
        default=900.0,
        validation_alias="OPPORTUNITY_DAILY_SCAN_RETRY_INTERVAL_SECONDS",
    )
    opportunity_daily_universe_list_id: str = Field(
        default="estudio",
        validation_alias="OPPORTUNITY_DAILY_UNIVERSE_LIST_ID",
    )
    opportunity_daily_propose_cap: int = Field(
        default=15, validation_alias="OPPORTUNITY_DAILY_PROPOSE_CAP"
    )
    opportunity_daily_account_id: str | None = Field(
        default=None, validation_alias="OPPORTUNITY_DAILY_ACCOUNT_ID"
    )
    # D2 — email Alarmas Estudio (off-by-default; requiere SMTP_* + EMAIL_TO).
    estudio_opinion_email_enabled: bool = Field(
        default=False, validation_alias="ESTUDIO_OPINION_EMAIL_ENABLED"
    )
    estudio_opinion_email_to: str | None = Field(
        default=None, validation_alias="ESTUDIO_OPINION_EMAIL_TO"
    )
    # R3 — digest operativo diario HTML tras eod-batch (off-by-default).
    daily_ops_digest_email_enabled: bool = Field(
        default=False, validation_alias="DAILY_OPS_DIGEST_EMAIL_ENABLED"
    )
    # R4 — adjuntar PDF al digest (off-by-default; requiere digest email).
    daily_ops_digest_pdf_enabled: bool = Field(
        default=False, validation_alias="DAILY_OPS_DIGEST_PDF_ENABLED"
    )

    @model_validator(mode="after")
    def compose_database_url(self) -> "Settings":
        # Si no se indicó DATABASE_URL en el entorno, se compone desde DB_*.
        # DB_PASSWORD vacío => sin credenciales si PostgreSQL local no las exige
        # (default de docker-compose usa user=bolsa y password bolsa_dev vía env).
        if not self.database_url:
            cred = f"{self.db_user}:{self.db_password}@" if self.db_password else f"{self.db_user}@"
            self.database_url = (
                f"postgresql+psycopg://{cred}{self.db_host}:{self.db_port}/{self.db_name}"
            )
        if self.database_url.startswith("postgresql://"):
            self.database_url = self.database_url.replace(
                "postgresql://", "postgresql+psycopg://", 1
            )
        # F2·6: si se activa contraseña de acceso (APP_PASSWORD), el secreto de
        # firma NO puede ser vacío ni el valor de desarrollo aún conocido.
        if self.app_password:
            secret = (self.app_auth_secret or "").strip()
            if not secret:
                raise ValueError(
                    "APP_PASSWORD activa requiere APP_AUTH_SECRET (secreto de firma) no vacío"
                )
            if secret == "bolsa-dev-secret":
                raise ValueError(
                    "APP_AUTH_SECRET no puedes ser 'bolsa-dev-secret' con APP_PASSWORD: usa un secreto aleatorio"
                )
        # F-SEG-1: fail-closed production. Fuera de dev/test/local/staging la app es
        # producción: NO debe arrancar con autenticación desactivada ni con secretos
        # de desarrollo conocidos. Esto convierte el antiguo aviso "degraded" de
        # /health en un bloqueo real de arranque.
        if is_production_environment(self.environment):
            if not self.app_password:
                raise ValueError(
                    "ENVIRONMENT=production exige APP_PASSWORD (autenticación no puede desactivarse en producción)"
                )
            secret = (self.app_auth_secret or "").strip()
            if not secret:
                raise ValueError(
                    "ENVIRONMENT=production exige APP_AUTH_SECRET (secreto de firma) no vacío"
                )
            if secret == "bolsa-dev-secret":
                raise ValueError(
                    "APP_AUTH_SECRET no puedes ser 'bolsa-dev-secret' en producción: usa un secreto aleatorio"
                )
        return self

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str | None) -> str | None:
        # Prisma suele añadir ?schema=public — psycopg no lo acepta en la URL
        if value and "?" in value:
            value = value.split("?", 1)[0]
        return value

    def owner_principal(self) -> str:
        """Id single-tenant estampado en cuentas nuevas y adjunto al request.

        Vacío o solo espacios cae a ``app`` para que auth-off y tests
        dejen el mismo ``user_id`` que el modo con ``APP_PASSWORD``.
        """
        return (self.app_owner_id or "").strip() or "app"

    def bootstrap_login(self) -> str:
        return (self.app_bootstrap_login or "").strip() or "app"

    def bootstrap_password(self) -> str | None:
        """Contraseña del admin bootstrap: APP_BOOTSTRAP_PASSWORD o APP_PASSWORD."""
        explicit = (self.app_bootstrap_password or "").strip()
        if explicit:
            return explicit
        legacy = (self.app_password or "").strip()
        return legacy or None

    def jwt_signing_key_resolved(self) -> str:
        """Clave HS256: JWT_SIGNING_KEY o APP_AUTH_SECRET (transición)."""
        dedicated = (self.jwt_signing_key or "").strip()
        if dedicated:
            return dedicated
        return self.app_auth_secret

    def __repr__(self) -> str:
        # F-SEG-2: un `repr(Settings)` accidental en un log/traceback no debe exponer
        # el secreto de firma, la contraseña de acceso ni las credenciales de la BD.
        fields = {f for f in self.__class__.model_fields}
        redacted = {
            "app_password": "********",
            "app_auth_secret": "********",
            "db_password": "********",
        }
        pieces = []
        for field in sorted(fields):
            if field in redacted:
                pieces.append(f"{field}={redacted[field]}")
                continue
            value = getattr(self, field, None)
            if field == "database_url" and isinstance(value, str):
                value = _redact_dsn_credentials(value)
            pieces.append(f"{field}={value!r}")
        return f"Settings({', '.join(pieces)})"


def _redact_dsn_credentials(url: str) -> str:
    """Oculta `user:pass@` de un DSN (p. ej. `bolsa:s3cr3t@`) dejando host/puerto/DB."""
    for scheme in ("postgresql+psycopg://", "postgresql://"):
        if url.startswith(scheme):
            rest = url[len(scheme) :]
            if "@" in rest:
                auth, host = rest.split("@", 1)
                user = auth.split(":", 1)[0]
                return f"{scheme}{user}:***@{host}"
            return url
    return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
