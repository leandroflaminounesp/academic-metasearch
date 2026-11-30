from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Tuple
import os
from dotenv import load_dotenv


@dataclass
class Settings:
    """Configurações de execução carregadas com segurança a partir de .env e CLI."""

    academic_email: str = ""
    openalex_api_key: str = ""
    s2_api_key: str = ""

    output_dir: Path = Path("output")
    max_workers: int = 8
    csv_flush_interval: int = 10
    score_minimo: float = 0.0
    timeout_padrao: Tuple[int, int] = (5, 25)
    timeout_oai: Tuple[int, int] = (3, 5)

    delays: Dict[str, float] = field(
        default_factory=lambda: {
            "openalex": 0.15,
            "crossref": 0.20,
            "semantic_scholar": 1.10,
            "oasisbr": 0.80,
            "scielo": 1.20,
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
            return f"AcademicMetasearch/1.0 (mailto:{self.academic_email})"
        return "AcademicMetasearch/1.0"

    @classmethod
    def from_env(
        cls,
        output_dir: str = "output",
        max_workers: int | None = None,
        score_minimo: float | None = None,
    ) -> "Settings":
        load_dotenv()
        env_workers = int(os.getenv("MAX_WORKERS_PARALELOS") or "8")
        return cls(
            academic_email=os.getenv("ACADEMIC_EMAIL", "").strip(),
            openalex_api_key=os.getenv("OPENALEX_API_KEY", "").strip(),
            s2_api_key=os.getenv("S2_API_KEY", "").strip(),
            output_dir=Path(output_dir),
            max_workers=max_workers if max_workers is not None else env_workers,
            score_minimo=score_minimo if score_minimo is not None else 0.0,
        )
