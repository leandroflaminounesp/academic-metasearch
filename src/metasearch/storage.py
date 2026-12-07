from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple
import re
import sqlite3
import unicodedata

import numpy as np
import pandas as pd

_RE_CTRL_EXCEL = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]")
_RE_DOI = re.compile(r"(10\.\d{4,9}/[^\s\"'<>?#]+)", re.IGNORECASE)

ARQUIVOS_SAIDA_GERADOS = (
    "checkpoint_busca.db",
    "checkpoint_busca.db-wal",
    "checkpoint_busca.db-shm",
    "resultados_busca.csv",
    "resultados_busca.xlsx",
    "auditoria_apis.log",
)

AUTOR_NAO_INFORMADO = "Autor não informado"
VEICULO_GENERICO = "Fonte Acadêmica"

# Limiares da deduplicação híbrida (docs/specs/project_spec.md)
MIN_CHARS_TITULO_BASE = 28
MIN_CHARS_SIMILARIDADE = 20
LIMIAR_SIMILARIDADE = 0.92

_PARTICULAS_NOMES = {"dos", "das", "del", "der", "den", "van", "von", "los", "las", "and", "et"}

_COLUNAS_TRABALHOS = (
    "titulo_norm",
    "id_registro",
    "fonte_api",
    "tokens_capturados",
    "score_confianca",
    "titulo",
    "autores",
    "veiculo_repositorio",
    "ano",
    "url",
    "query_origem",
    "doi_norm",
)


@contextmanager
def _conectar(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Abre a conexão, faz commit/rollback da transação e SEMPRE fecha a conexão ao sair."""
    conn = sqlite3.connect(db_path, timeout=60.0)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def limpar_resultados_pasta(output_dir: Path) -> List[str]:
    """Remove resultados/logs/checkpoints anteriores preservando arquivos .txt de configuração."""
    removidos: List[str] = []
    if not output_dir.exists():
        return removidos
    for nome in ARQUIVOS_SAIDA_GERADOS:
        alvo = output_dir / nome
        if alvo.exists() and alvo.is_file():
            alvo.unlink()
            removidos.append(nome)
    return removidos


def _sem_acentos(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", texto or "")
        if not unicodedata.combining(c)
    )


@lru_cache(maxsize=65536)
def normalizar_titulo(titulo: str, ano: Any = "") -> str:
    t_norm = re.sub(r"\W+", "", _sem_acentos((titulo or "").lower()))
    if not t_norm:
        return ""
    ano_str = str(ano or "").strip()[:4]
    if len(t_norm) < 12 and ano_str.isdigit():
        return f"{t_norm}_{ano_str}"
    return t_norm


def extrair_doi_normalizado(url: str) -> str:
    """Extrai e normaliza o identificador DOI a partir da URL retornada pela API."""
    m = _RE_DOI.search(url or "")
    if not m:
        return ""
    return m.group(1).rstrip(".,;)]}").lower().strip()


@lru_cache(maxsize=65536)
def normalizar_titulo_sem_subtitulo(titulo: str) -> str:
    """Extrai a parte principal do título (antes de ':' ou travessão) se tiver extensão segura."""
    base = re.split(r"\s*(?::|—|–|\s-\s)\s*", (titulo or "").strip(), maxsplit=1)[0]
    norm = normalizar_titulo(base)
    if len(norm) >= MIN_CHARS_TITULO_BASE:
        return norm
    return ""


def _tokens_autores(autores: str) -> Set[str]:
    """Tokens de nomes (>= 3 letras, sem acento) usados para checar compatibilidade de autoria."""
    if not autores or autores.strip() == AUTOR_NAO_INFORMADO:
        return set()
    tokens = re.findall(r"[a-z]{3,}", _sem_acentos(autores).lower())
    return {t for t in tokens if t not in _PARTICULAS_NOMES}


def _autores_compativeis(autores_a: str, autores_b: str) -> bool:
    """Sem autoria conhecida em um dos lados não há evidência contra; senão exige 1 nome em comum."""
    tok_a, tok_b = _tokens_autores(autores_a), _tokens_autores(autores_b)
    if not tok_a or not tok_b:
        return True
    return bool(tok_a & tok_b)


def _anos_compativeis(ano_a: str, ano_b: str) -> bool:
    return not ano_a or not ano_b or ano_a == ano_b


def _limpar_dataframe_excel(df: pd.DataFrame) -> pd.DataFrame:
    df_out = df.copy()
    for col in df_out.select_dtypes(include=["object", "string"]).columns:
        df_out[col] = df_out[col].apply(
            lambda v: _RE_CTRL_EXCEL.sub(" ", v) if isinstance(v, str) else v
        )
    return df_out


def inicializar_checkpoint_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with _conectar(db_path) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS queries_processadas (
                query TEXT PRIMARY KEY,
                processado_em TEXT,
                qtd_novos_registros INTEGER
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS trabalhos_coletados (
                titulo_norm TEXT PRIMARY KEY,
                id_registro TEXT,
                fonte_api TEXT,
                tokens_capturados TEXT,
                score_confianca REAL,
                titulo TEXT,
                autores TEXT,
                veiculo_repositorio TEXT,
                ano TEXT,
                url TEXT,
                query_origem TEXT,
                doi_norm TEXT
            )
        """)
        colunas_existentes = {row[1] for row in conn.execute("PRAGMA table_info(trabalhos_coletados)")}
        if "doi_norm" not in colunas_existentes:
            conn.execute("ALTER TABLE trabalhos_coletados ADD COLUMN doi_norm TEXT DEFAULT ''")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_trabalhos_doi ON trabalhos_coletados(doi_norm)")
        # Títulos (e títulos principais) de registros absorvidos pela deduplicação: preservam a
        # memória das grafias já vistas entre lotes, mesmo quando o título do vencedor é outro.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS variantes_titulo (
                variante TEXT NOT NULL,
                tipo TEXT NOT NULL,
                titulo_norm TEXT NOT NULL,
                PRIMARY KEY (variante, tipo)
            )
        """)


def obter_queries_ja_concluidas(db_path: Path) -> set[str]:
    with _conectar(db_path) as conn:
        return {row[0] for row in conn.execute("SELECT query FROM queries_processadas")}


def obter_total_acumulado_sqlite(db_path: Path) -> int:
    with _conectar(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) FROM trabalhos_coletados").fetchone()
        return int(row[0]) if row else 0


@dataclass
class _Candidato:
    """Registro já gravado, com campos derivados pré-calculados para a deduplicação."""

    dados: Dict[str, Any]
    linha: int
    base: str = ""

    @property
    def chave(self) -> str:
        return str(self.dados["titulo_norm"])

    @property
    def ano(self) -> str:
        return str(self.dados.get("ano") or "")


# Vetor de contagem de caracteres da chave normalizada: a-z, 0-9, "_" e um balde "outros".
# min(contagens) somado é um limite superior de SequenceMatcher.ratio() (o mesmo de quick_ratio).
_DIM_VETOR = 38


@lru_cache(maxsize=65536)
def _vetor_caracteres(chave: str) -> np.ndarray:
    cps = np.frombuffer(chave.encode("utf-32-le"), dtype=np.uint32)
    codigos = np.full(cps.shape, 37, dtype=np.int64)
    letras = (cps >= 97) & (cps <= 122)
    digitos = (cps >= 48) & (cps <= 57)
    codigos[letras] = cps[letras] - 97
    codigos[digitos] = cps[digitos] - 48 + 26
    codigos[cps == 95] = 36
    vetor = np.bincount(codigos, minlength=_DIM_VETOR).astype(np.int32)
    vetor.setflags(write=False)  # instância compartilhada pelo cache
    return vetor


class _IndiceDeduplicacao:
    """
    Índice em memória dos registros gravados, montado uma vez por gravação de lote.

    Substitui a varredura SQL + renormalização de todos os títulos para cada registro novo.
    Na camada fuzzy, ano, números do título, comprimento e o limite superior de similaridade
    são filtrados de forma vetorizada; só os poucos candidatos restantes vão ao SequenceMatcher.
    """

    def __init__(self) -> None:
        self.registros: Dict[str, _Candidato] = {}
        self.por_doi: Dict[str, str] = {}
        self.por_titulo: Dict[str, str] = {}
        self.por_base: Dict[str, Dict[str, None]] = defaultdict(dict)
        self._chaves_por_linha: List[str] = []
        self._codigos_ano: Dict[str, int] = {"": 0}
        self._codigos_nums: Dict[Tuple[str, ...], int] = {}
        capacidade = 256
        self._vetores = np.zeros((capacidade, _DIM_VETOR), dtype=np.int32)
        self._tamanhos = np.zeros(capacidade, dtype=np.int32)
        self._anos = np.zeros(capacidade, dtype=np.int32)
        self._nums = np.zeros(capacidade, dtype=np.int32)

    @classmethod
    def carregar(cls, conn: sqlite3.Connection) -> "_IndiceDeduplicacao":
        indice = cls()
        cursor = conn.execute(f"SELECT {', '.join(_COLUNAS_TRABALHOS)} FROM trabalhos_coletados ORDER BY rowid")
        for row in cursor:
            indice.adicionar(dict(zip(_COLUNAS_TRABALHOS, row, strict=True)))
        for variante, tipo, chave in conn.execute("SELECT variante, tipo, titulo_norm FROM variantes_titulo"):
            if chave in indice.registros:
                indice._indexar_variante(variante, tipo, chave)
        return indice

    def _indexar_variante(self, variante: str, tipo: str, chave: str) -> bool:
        if tipo == "titulo":
            if variante in self.por_titulo:
                return False
            self.por_titulo[variante] = chave
            return True
        if chave in self.por_base[variante]:
            return False
        self.por_base[variante][chave] = None
        return True

    def registrar_variantes(self, chave: str, t_norm: str, titulo: str) -> List[Tuple[str, str, str]]:
        """Associa o título absorvido (e seu título principal) ao registro; devolve o que for novo."""
        novas: List[Tuple[str, str, str]] = []
        for variante, tipo in ((t_norm, "titulo"), (normalizar_titulo_sem_subtitulo(titulo), "base")):
            if variante and self._indexar_variante(variante, tipo, chave):
                novas.append((variante, tipo, chave))
        return novas

    def _codigo_ano(self, ano: str) -> int:
        return self._codigos_ano.setdefault(ano, len(self._codigos_ano))

    def _codigo_nums(self, texto: str) -> int:
        nums = tuple(re.findall(r"\d+", texto))
        return self._codigos_nums.setdefault(nums, len(self._codigos_nums))

    def adicionar(self, dados: Dict[str, Any]) -> None:
        linha = len(self._chaves_por_linha)
        if linha == len(self._tamanhos):
            nova = 2 * linha
            self._vetores = np.resize(self._vetores, (nova, _DIM_VETOR))
            self._tamanhos = np.resize(self._tamanhos, nova)
            self._anos = np.resize(self._anos, nova)
            self._nums = np.resize(self._nums, nova)
        cand = _Candidato(dados=dados, linha=linha)
        chave = cand.chave
        self._chaves_por_linha.append(chave)
        self._vetores[linha] = _vetor_caracteres(chave)
        self._tamanhos[linha] = len(chave)
        self._nums[linha] = self._codigo_nums(chave)
        self.registros[chave] = cand
        self.por_titulo[chave] = chave
        self._indexar_derivados(cand)

    def atualizar(self, chave: str, dados: Dict[str, Any]) -> None:
        cand = self.registros[chave]
        if cand.base:
            self.por_base[cand.base].pop(chave, None)
        cand.dados = dados
        self._indexar_derivados(cand)

    def _indexar_derivados(self, cand: _Candidato) -> None:
        cand.base = normalizar_titulo_sem_subtitulo(cand.dados.get("titulo") or "")
        doi = cand.dados.get("doi_norm") or ""
        if doi:
            self.por_doi.setdefault(doi, cand.chave)
        titulo_atual = normalizar_titulo(cand.dados.get("titulo") or "", cand.ano)
        if titulo_atual:
            self.por_titulo.setdefault(titulo_atual, cand.chave)
        if cand.base:
            self.por_base[cand.base][cand.chave] = None
        self._anos[cand.linha] = self._codigo_ano(cand.ano)

    def _compativel(self, cand: _Candidato, doi: str, ano: str, autores: str) -> bool:
        doi_cand = cand.dados.get("doi_norm") or ""
        if doi and doi_cand and doi != doi_cand:
            return False
        return _anos_compativeis(ano, cand.ano) and _autores_compativeis(autores, cand.dados.get("autores") or "")

    def _candidatos_fuzzy(self, t_norm: str, ano: str) -> List[_Candidato]:
        """Pré-filtro vetorizado (necessário, nunca suficiente) da camada de similaridade."""
        total = len(self._chaves_por_linha)
        if total == 0:
            return []
        tam_a = len(t_norm)
        tamanhos = self._tamanhos[:total]
        mascara = tamanhos >= MIN_CHARS_SIMILARIDADE
        mascara &= np.abs(tamanhos - tam_a) <= np.maximum(12, (np.maximum(tamanhos, tam_a) * 0.15).astype(np.int32))
        nums = tuple(re.findall(r"\d+", t_norm))
        if nums not in self._codigos_nums:
            return []
        mascara &= self._nums[:total] == self._codigos_nums[nums]
        if ano:
            anos = self._anos[:total]
            mascara &= (anos == self._codigos_ano.get(ano, -1)) | (anos == 0)
        linhas = np.flatnonzero(mascara)
        if linhas.size == 0:
            return []
        comuns = np.minimum(self._vetores[linhas], _vetor_caracteres(t_norm)).sum(axis=1)
        # Mantém quem PODE atingir o limiar (folga mínima para arredondamento; a checagem exata vem depois)
        limite = LIMIAR_SIMILARIDADE * (tam_a + tamanhos[linhas]) - 1e-9
        linhas = linhas[2.0 * comuns >= limite]
        return [self.registros[self._chaves_por_linha[i]] for i in linhas]

    def buscar(self, t_norm: str, doi: str, titulo: str, ano: str, autores: str) -> Optional[str]:
        """
        Deduplicação híbrida em 3 camadas (retorna a chave do registro existente ou None):
          1) DOI normalizado idêntico;
          2) título normalizado idêntico (sem acentos/pontuação);
          3) mesmo trabalho com e sem subtítulo, ou similaridade >= 0.92, desde que ano, DOI e
             autoria não se contradigam. Dois títulos com o MESMO título principal e subtítulos
             DIFERENTES não são fundidos (são, em geral, trabalhos distintos).
        """
        if doi and doi in self.por_doi:
            return self.por_doi[doi]
        if t_norm in self.por_titulo:
            return self.por_titulo[t_norm]

        # 3a) Registro novo tem subtítulo e o título principal dele é o título completo de um existente
        base_nova = normalizar_titulo_sem_subtitulo(titulo)
        if base_nova and base_nova != t_norm:
            chave = self.por_titulo.get(base_nova)
            if chave is not None and self._compativel(self.registros[chave], doi, ano, autores):
                return chave
        # 3b) Registro existente tem subtítulo e o título principal dele é o título completo do novo
        for chave in self.por_base.get(t_norm, {}):
            if self._compativel(self.registros[chave], doi, ano, autores):
                return chave

        # 3c) Similaridade alta no mesmo ano (ou com ano ausente em um dos lados)
        if len(t_norm) < MIN_CHARS_SIMILARIDADE:
            return None
        for cand in self._candidatos_fuzzy(t_norm, ano):
            if doi and cand.dados.get("doi_norm"):
                continue
            if SequenceMatcher(None, t_norm, cand.chave).ratio() < LIMIAR_SIMILARIDADE:
                continue
            if _autores_compativeis(autores, cand.dados.get("autores") or ""):
                return cand.chave
        return None


def _autores_validos(autores: str) -> bool:
    return bool(autores) and autores.strip() != AUTOR_NAO_INFORMADO


def _mesclar_registros(vencedor: Dict[str, Any], perdedor: Dict[str, Any]) -> Dict[str, Any]:
    """
    Mantém o registro de maior score como unidade coerente (ID, fonte, tokens, score, URL e origem
    do mesmo trabalho) e só preenche lacunas com o outro: autoria ausente, URL/DOI/ano vazios e
    subtítulo que estende o título principal.
    """
    final = dict(vencedor)
    tit_v, tit_p = vencedor.get("titulo") or "", perdedor.get("titulo") or ""
    norm_v, norm_p = normalizar_titulo(tit_v), normalizar_titulo(tit_p)
    if len(norm_p) > len(norm_v) and norm_p.startswith(norm_v):
        final["titulo"] = tit_p
    if not _autores_validos(final.get("autores") or "") and _autores_validos(perdedor.get("autores") or ""):
        final["autores"] = perdedor["autores"]
    if (final.get("veiculo_repositorio") or VEICULO_GENERICO) == VEICULO_GENERICO and perdedor.get("veiculo_repositorio"):
        final["veiculo_repositorio"] = perdedor["veiculo_repositorio"]
    for campo in ("url", "doi_norm", "ano"):
        if not final.get(campo) and perdedor.get(campo):
            final[campo] = perdedor[campo]
    final["titulo_norm"] = vencedor["titulo_norm"]
    return final


def _registro_para_linha(reg: Dict[str, Any], t_norm: str, ano: str, doi: str, origem: str) -> Dict[str, Any]:
    return {
        "titulo_norm": t_norm,
        "id_registro": reg.get("ID_Registro", ""),
        "fonte_api": reg.get("Fonte_API", ""),
        "tokens_capturados": reg.get("Tokens_Capturados", ""),
        "score_confianca": float(reg.get("Score_Confianca", 0.0) or 0.0),
        "titulo": reg.get("Titulo", "") or "",
        "autores": reg.get("Autores", "") or "",
        "veiculo_repositorio": reg.get("Veiculo_Repositorio", "") or "",
        "ano": ano,
        "url": reg.get("URL", "") or "",
        "query_origem": origem,
        "doi_norm": doi,
    }


def salvar_checkpoint_query(
    db_path: Path,
    csv_path: Path,
    query: str,
    registros_query: List[Dict[str, Any]],
    forcar_dump_csv: bool = False,
    query_origem: Optional[str] = None,
) -> Tuple[int, int]:
    novos = 0
    origem_final = query_origem if query_origem is not None else query
    colunas_sql = ", ".join(_COLUNAS_TRABALHOS)
    marcadores = ", ".join("?" for _ in _COLUNAS_TRABALHOS)
    atribuicoes = ", ".join(f"{c} = ?" for c in _COLUNAS_TRABALHOS if c != "titulo_norm")

    with _conectar(db_path) as conn:
        indice = _IndiceDeduplicacao.carregar(conn)
        for reg in registros_query:
            titulo_raw = reg.get("Titulo", "") or ""
            ano_raw = str(reg.get("Ano", "") or "").strip()[:4]
            t_norm = normalizar_titulo(titulo_raw, ano_raw)
            if not t_norm:
                continue
            doi_norm = extrair_doi_normalizado(reg.get("URL", "") or "")
            novo = _registro_para_linha(reg, t_norm, ano_raw, doi_norm, origem_final)

            chave_existente = indice.buscar(t_norm, doi_norm, titulo_raw, ano_raw, novo["autores"])
            if chave_existente is None:
                conn.execute(
                    f"INSERT INTO trabalhos_coletados ({colunas_sql}) VALUES ({marcadores})",
                    tuple(novo[c] for c in _COLUNAS_TRABALHOS),
                )
                indice.adicionar(novo)
                novos += 1
                continue

            existente = indice.registros[chave_existente].dados
            if novo["score_confianca"] > float(existente.get("score_confianca") or 0.0):
                final = _mesclar_registros({**novo, "titulo_norm": chave_existente}, existente)
            else:
                final = _mesclar_registros(existente, novo)
            if final != existente:
                conn.execute(
                    f"UPDATE trabalhos_coletados SET {atribuicoes} WHERE titulo_norm = ?",
                    tuple(final[c] for c in _COLUNAS_TRABALHOS if c != "titulo_norm") + (chave_existente,),
                )
                indice.atualizar(chave_existente, final)
            conn.executemany(
                "INSERT OR IGNORE INTO variantes_titulo (variante, tipo, titulo_norm) VALUES (?, ?, ?)",
                indice.registrar_variantes(chave_existente, t_norm, titulo_raw),
            )

        conn.execute(
            """
            INSERT OR REPLACE INTO queries_processadas (query, processado_em, qtd_novos_registros)
            VALUES (?, ?, ?)
            """,
            (query, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), novos),
        )
        total_acumulado = int(conn.execute("SELECT COUNT(*) FROM trabalhos_coletados").fetchone()[0])

    if forcar_dump_csv and total_acumulado > 0:
        df = carregar_dataframe_consolidado(db_path)
        if not df.empty:
            csv_path.parent.mkdir(parents=True, exist_ok=True)
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")

    return novos, total_acumulado


def carregar_dataframe_consolidado(db_path: Path) -> pd.DataFrame:
    with _conectar(db_path) as conn:
        return pd.read_sql_query("""
            SELECT
                id_registro AS "ID_Registro",
                fonte_api AS "Fonte_API",
                tokens_capturados AS "Tokens_Capturados",
                score_confianca AS "Score_Confianca",
                titulo AS "Titulo",
                autores AS "Autores",
                veiculo_repositorio AS "Veiculo_Repositorio",
                ano AS "Ano",
                url AS "URL",
                query_origem AS "Query_Origem"
            FROM trabalhos_coletados
            ORDER BY score_confianca DESC, ano DESC, titulo ASC
        """, conn)


def exportar_resultados(df: pd.DataFrame, csv_path: Path, excel_path: Path) -> None:
    if df.empty:
        return
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    try:
        from openpyxl.utils import get_column_letter

        df_excel = _limpar_dataframe_excel(df)
        with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
            df_excel.to_excel(writer, index=False, sheet_name="Resultados")
            ws = writer.sheets["Resultados"]
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for col_idx, col_name in enumerate(df_excel.columns, start=1):
                amostra = [len(str(col_name))] + [
                    len(str(val)) for val in df_excel[col_name].head(100)
                ]
                ws.column_dimensions[get_column_letter(col_idx)].width = min(
                    max(max(amostra) + 3, 12), 55
                )
    except Exception as exc:  # noqa: BLE001 - exportação secundária (o CSV já foi salvo); avisa e segue
        print(f"[AVISO] Não foi possível gerar o arquivo Excel ({excel_path}): {exc}")
