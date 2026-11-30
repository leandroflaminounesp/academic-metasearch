from unittest.mock import patch
import pandas as pd

from metasearch.interactive import executar_modo_interativo


def test_modo_interativo_cancela_quando_usuario_diz_nao(capsys):
    with patch("builtins.input", side_effect=["n"]):
        rc = executar_modo_interativo()
    out = capsys.readouterr().out
    assert rc == 0
    assert "QUADRO DE INDEXACOES E DISTINCAO POR TIERS" in out
    assert "Quando quiser iniciar" in out


def test_modo_interativo_abre_txt_espera_continuar_e_executa(tmp_path):
    kw_file = tmp_path / "minhas_buscas.txt"
    out_dir = tmp_path / "saida"
    respostas = iter([
        "s",                      # 1) deseja iniciar?
        "pesquisador@unesp.br",   # 2) e-mail academico (clausula polite pool)
        "geral",                  # 3) bloco
        "n",                      # 4) sem OAI-PMH
        str(kw_file),             # 5) arquivo .txt (sera criado automaticamente)
        str(out_dir),             # 6) pasta de saida
        "continuar",              # 7) apos salvar o .txt
        "n",                      # 8) nao abrir pasta ao final
    ])

    with (
        patch("builtins.input", side_effect=lambda _: next(respostas)),
        patch("metasearch.interactive.abrir_arquivo_editor", return_value=True) as mock_editor,
        patch("metasearch.interactive.executar_pipeline", return_value=pd.DataFrame([{"Titulo": "OK"}])) as mock_pipe,
    ):
        rc = executar_modo_interativo()

    assert rc == 0
    assert kw_file.exists()
    mock_editor.assert_called_once()
    mock_pipe.assert_called_once()
    assert mock_pipe.call_args.kwargs["bloco"] == "geral"
    assert mock_pipe.call_args.kwargs["settings"].academic_email == "pesquisador@unesp.br"
