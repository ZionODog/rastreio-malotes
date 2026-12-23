"""Máquina de estados do malote. Sem Flask nem banco, para ser fácil de testar."""

CRIADO = "Criado na Origem"
INDO_PARA_CD = "Em trânsito para Centro de Distribuição"
NO_CD = "Recebido no Centro de Distribuição"
INDO_PARA_DESTINO = "Em trânsito para o destino final"
ENTREGUE = "Entregue"


def proximo_status(atual: str, rota_direta: bool) -> str | None:
    """Devolve o próximo status, ou None se o malote já foi entregue.

    `rota_direta` é True quando a origem ou o destino já é um centro de
    distribuição, caso em que o malote não precisa passar por outro.
    """
    if atual == ENTREGUE:
        return None
    if atual == CRIADO:
        return INDO_PARA_DESTINO if rota_direta else INDO_PARA_CD
    transicoes = {
        INDO_PARA_CD: NO_CD,
        NO_CD: INDO_PARA_DESTINO,
        INDO_PARA_DESTINO: ENTREGUE,
    }
    if atual not in transicoes:
        raise ValueError(f"Status desconhecido: {atual}")
    return transicoes[atual]
