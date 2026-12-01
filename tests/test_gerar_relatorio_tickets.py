import json
import sqlite3
from datetime import date

import gerar_relatorio_tickets as relatorio


def test_batches_group_tickets_within_configured_ticket_limit(monkeypatch):
    monkeypatch.setattr(relatorio, "COPILOT_MAX_BATCH_TICKETS", 2)
    monkeypatch.setattr(relatorio, "COPILOT_MAX_BATCH_CHARS", 10000)
    entries = [
        ({"id": ticket_id, "titulo": f"Ticket {ticket_id}"}, "Histórico.")
        for ticket_id in (1, 2, 3)
    ]

    batches, skipped = relatorio.build_copilot_batches(entries)

    assert [len(batch) for batch in batches] == [2, 1]
    assert skipped == {}


def test_oversized_ticket_is_not_truncated_or_sent(monkeypatch):
    monkeypatch.setattr(relatorio, "COPILOT_MAX_BATCH_CHARS", 10)
    entries = [({"id": 7, "titulo": "Ticket"}, "Histórico integral")]

    batches, skipped = relatorio.build_copilot_batches(entries)

    assert batches == []
    assert "7" in skipped
    assert "histórico integral preservado" in skipped["7"]


def test_parse_copilot_response_keeps_ticket_id_and_analysis_fields():
    response = {
        "tickets": [
            {
                "ticket_id": 42,
                "motivo": "Falha relatada",
                "descricao_ocorrido": "Ação não concluída",
                "historico_resumido": "Encaminhado à equipe.",
                "caminho_ticket": "Suporte > equipe técnica",
                "providencias_tomadas": "Equipe verificou o cadastro.",
                "solucao_encontrada": "Ajuste confirmado.",
                "observacao_analise": "Baseado nas mensagens do ticket.",
            }
        ]
    }

    result = relatorio.parse_copilot_response(json.dumps(response))

    assert result["42"]["providencias_tomadas"] == "Equipe verificou o cadastro."
    assert result["42"]["solucao_encontrada"] == "Ajuste confirmado."


def test_report_preserves_originals_when_copilot_cli_is_unavailable(tmp_path, monkeypatch):
    db_path = tmp_path / "tickets.db"
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE tickets (
            id INTEGER PRIMARY KEY, prioridade TEXT, titulo TEXT, criado_data TEXT,
            categoria TEXT, subcategoria TEXT, descricao TEXT, solucao TEXT,
            status TEXT, responsavel_atual TEXT, enriquecido INTEGER
        );
        CREATE TABLE movimentacoes (
            id INTEGER PRIMARY KEY, ticket_id INTEGER, data_movimentacao TEXT,
            autor TEXT, tipo TEXT, de_status TEXT, para_status TEXT, comentario TEXT
        );
        CREATE TABLE mensagens (
            id INTEGER PRIMARY KEY, ticket_id INTEGER, data_hora TEXT, autor TEXT,
            tipo TEXT, area_origem TEXT, area_destino TEXT, analista_destino TEXT,
            conteudo TEXT
        );
        INSERT INTO tickets VALUES (
            1, 'Alta', 'Título original', '2026-10-01', 'Extinção',
            'Motivo cadastrado', 'Descrição original', 'Solução cadastrada',
            'Resolvido', 'Analista', 1
        );
        INSERT INTO movimentacoes VALUES (
            1, 1, '2026-10-02', 'Equipe A', 'Encaminhamento',
            'Aberto', 'Em análise', 'Verificação iniciada'
        );
        INSERT INTO mensagens VALUES (
            1, 1, '2026-10-03', 'Equipe B', 'Resposta',
            'Atendimento', 'Técnica', 'Analista', 'Ajuste realizado'
        );
        """
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(relatorio, "COPILOT_ENABLED", True)
    monkeypatch.setattr(relatorio.shutil, "which", lambda _: None)

    frame, _ = relatorio.build_report(
        db_path, date(2026, 10, 1), date(2026, 10, 31), copilot_confirmed=True
    )

    ticket = frame.iloc[0]
    assert ticket["Descrição original"] == "Descrição original"
    assert ticket["Descrição do ocorrido"] == "Descrição original"
    assert ticket["Solução cadastrada"] == "Solução cadastrada"
    assert "Verificação iniciada" in ticket["Histórico integral"]
    assert "Ajuste realizado" in ticket["Histórico integral"]
    assert "não encontrado" in ticket["Observação da análise"]
