from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Tuple
import os
from dotenv import load_dotenv


@dataclass
class Settings:
    """Configurações de execução carregadas com segurança a partir de .env, CLI e prompt."""

    academic_email: str = ""
    openalex_api_key: str = ""
    s2_api_key: str = ""
    core_api_key: str = ""

    output_dir: Path = Path("output")
    max_workers: int = 8
    csv_flush_interval: int = 10
    score_minimo: float = 0.0
    timeout_padrao: Tuple[int, int] = (5, 25)
    timeout_oai: Tuple[int, int] = (3, 6)

    delays: Dict[str, float] = field(
        default_factory=lambda: {
            "openalex": 0.15,
            "crossref": 0.25,
            "semantic_scholar": 1.20,
            "core": 1.00,
            "doaj": 0.80,
            "openaire": 0.50,
            "hal": 0.50,
            "oasisbr": 1.00,
            "bdtd": 1.00,
            "brcris": 1.00,
            "la_referencia": 1.00,
            "scielo": 1.50,
            "arxiv": 3.00,
            "europe_pmc": 0.50,
            "pubmed": 0.40,
            "eric": 0.50,
            "datacite": 0.50,
            "zenodo": 0.60,
            "dataverse": 1.00,
            "oai": 1.00,
        }
    )

    @property
    def db_path(self) -> Path:
        return self.output_dir / "checkpoint_busca.db"

    @property
    def csv_path(self) -> Path:
        return self.output_dir / "resultados_busca.csv"

    @property
    def excel_path(self) -> Path:
        return self.output_dir / "resultados_busca.xlsx"

    @property
    def log_path(self) -> Path:
        return self.output_dir / "auditoria_apis.log"

    @property
    def user_agent(self) -> str:
        if self.academic_email:
            return f"AcademicMetasearch/1.2 (mailto:{self.academic_email})"
        return "AcademicMetasearch/1.2"

    @classmethod
    def from_env(
        cls,
        output_dir: str = "output",
        max_workers: int | None = None,
        score_minimo: float | None = None,
        academic_email: str | None = None,
    ) -> "Settings":
        load_dotenv()
        env_workers = int(os.getenv("MAX_WORKERS_PARALELOS") or "8")
        email_final = (academic_email or os.getenv("ACADEMIC_EMAIL", "")).strip()
        return cls(
            academic_email=email_final,
            openalex_api_key=os.getenv("OPENALEX_API_KEY", "").strip(),
            s2_api_key=os.getenv("S2_API_KEY", "").strip(),
            core_api_key=os.getenv("CORE_API_KEY", "").strip(),
            output_dir=Path(output_dir),
            max_workers=max_workers if max_workers is not None else env_workers,
            score_minimo=score_minimo if score_minimo is not None else 0.0,
        )
