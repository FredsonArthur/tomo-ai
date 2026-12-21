"""
Controlador de chat (Tomo AI)
-----------------------------
Toda a lógica de uma conversa, sem interface: escolher o modo na primeira mensagem, configurar a
aventura ou o personagem, responder em cada modo (Assistente "só as fontes", Mestre, Jogador, ou
fluxo agêntico com ferramentas e confirmação humana), gerar o feedback e salvar tudo no banco.

O resultado de cada ação é um `Turno`. Mensagens que não precisam do modelo (avisos, recusas,
saudações ou respostas agênticas síncronas) já vêm salvas ou prontas; quando há streaming, itere
`turno.tokens()` (de preferência fora da thread da interface) e depois chame `turno.concluir()`.
Quando o agente solicitar confirmação humana para uma ação com efeito (ex.: gravar rascunho em disco),
`turno.aguardando_confirmacao` será True e a interface deve chamar `confirmar_acao(chat_id, confirmado)`.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Optional

from rpgassistant.core import policy
from rpgassistant.core.chats import GerenciadorDeChats
from rpgassistant.core.mode_selection import MSG_BOAS_VINDAS, MSG_REPETIR, escolher_modo
from rpgassistant.core.models import (
    PAPEL_ASSISTENTE,
    PAPEL_SISTEMA,
    PAPEL_USUARIO,
    TIPO_AJUDA,
    TIPO_AVISO,
    TIPO_FEEDBACK,
    Chat,
    MensagemChat,
)
from rpgassistant.core.modos import MODO_ASSISTENTE, MODO_JOGADOR, MODO_MESTRE, ROTULOS_MODO, normalizar
from rpgassistant.core.runtime import CoordenadorAgente, RespostaTurnoUI
from rpgassistant.core.tools import AcaoPendente
from rpgassistant.errors import (
    BaseVaziaError,
    BuscaNosLivrosError,
    ModoJaDefinidoError,
    OllamaError,
    RPGAssistantError,
)
from rpgassistant.modes import assistente, jogador, mestre

logger = logging.getLogger(__name__)

FASE_ESCOLHER_MODO = "escolher_modo"
FASE_CONFIGURAR = "configurar"
FASE_CONVERSA = "conversa"

# Chaves do estado salvo no chat
CENARIO, PERSONAGEM, ESTADO_COMBATE = "cenario", "personagem", "estado_combate"
NOME, FICHA, ARQUETIPO, ARQUETIPO_TEXTO = "nome", "ficha", "arquetipo", "arquetipo_texto"

# Comandos que o chat entende, escritos em minúsculas e sem acento (veja `ler_comando`).
COMANDOS_CONHECIDOS = ("/ajuda", "/feedback", "/assistente", "/mestre", "/jogador")

AJUDA_CHAT = """**Como usar**
- Cada chat tem um modo fixo (Assistente, Mestre ou Jogador), escolhido na primeira mensagem. Para usar outro modo, abra um novo chat.
- `/ajuda`: mostra esta ajuda.
- `/feedback`: no modo Jogador, a IA sai do personagem e analisa a sua condução como Mestre.
- Ações com efeito (como salvar rascunhos de sessão em disco) sempre pedem confirmação explícita antes de gravar.
- Um texto que começa com `/` seguido de outras palavras, como `/me ataca o goblin`, não é comando: é enviado como mensagem normal."""

_MSG_MODO_ATIVADO = {
    MODO_ASSISTENTE: "Modo **Assistente** ativado. Pergunte sobre regras e lore, ou peça NPCs, encontros e itens. "
                     "Respondo apenas com o que está nas fontes desta conversa.",
    MODO_MESTRE: "Modo **Mestre** ativado. Escolha o cenário e a sua ficha para eu abrir a aventura.",
    MODO_JOGADOR: "Modo **Jogador** ativado. Defina o personagem que vou interpretar e o perfil de jogador.",
}

_MSG_FALHA_AGENTE = (
    "Não foi possível concluir o turno com o agente. "
    "Verifique se o Ollama está em execução e se o modelo configurado está disponível."
)


def ler_comando(texto: str) -> str:
    """
    Diz se `texto` é um comando e devolve a palavra do comando (minúscula e sem acento), ou "" se não for.
    """
    if not texto.startswith("/"):
        return ""
    palavras = normalizar(texto).split()
    primeira = palavras[0]
    if primeira in COMANDOS_CONHECIDOS or len(palavras) == 1:
        return primeira
    return ""


class Turno:
    """
    Resultado de uma ação do usuário. `salvas` são as mensagens já gravadas. Se houver trabalho com o
    modelo, `tokens()` o executa e entrega o texto aos poucos, e `concluir()` grava a resposta final.
    Também carrega metadados agênticos (`resposta_agente`, `aguardando_confirmacao`, `acao_pendente`).
    """

    def __init__(
        self,
        salvas: Optional[List[MensagemChat]] = None,
        produzir: Optional[Callable[[], Iterator[str]]] = None,
        concluir: Optional[Callable[[str], MensagemChat]] = None,
        descartar: Optional[Callable[[], None]] = None,
        visivel: Optional[Callable[[str], str]] = None,
        resposta_agente: Optional[RespostaTurnoUI] = None,
    ) -> None:
        self.salvas: List[MensagemChat] = list(salvas or [])
        self._produzir = produzir
        self._concluir = concluir
        self._descartar = descartar
        self._visivel = visivel or (lambda texto: texto)
        self.resposta_agente = resposta_agente
        self.texto = ""
        self.resposta: Optional[MensagemChat] = self.salvas[-1] if (self.salvas and produzir is None) else None

    @property
    def precisa_modelo(self) -> bool:
        """True se o turno ainda depende do modelo em streaming."""
        return self._produzir is not None

    @property
    def aguardando_confirmacao(self) -> bool:
        """True se o agente pausou esperando confirmação humana para ação com efeito."""
        return bool(self.resposta_agente and self.resposta_agente.aguardando_confirmacao)

    @property
    def acao_pendente(self) -> Optional[AcaoPendente]:
        return self.resposta_agente.acao_pendente if self.resposta_agente else None

    def texto_visivel(self) -> str:
        """O texto acumulado, já ajustado para exibição."""
        return self._visivel(self.texto)

    def tokens(self) -> Iterator[str]:
        """Entrega a resposta aos poucos. Se o Ollama falhar no meio, a pergunta é desfeita."""
        if self._produzir is None:
            return
        try:
            for parte in self._produzir():
                self.texto += parte
                yield parte
        except OllamaError:
            self._desfazer()
            raise

    def cancelar(self) -> None:
        """O usuário apertou Parar: desfaz a pergunta salva, como se o modelo tivesse falhado."""
        self._desfazer()

    def concluir(self) -> Optional[MensagemChat]:
        """Grava a resposta final. Devolve a mensagem salva (ou None se o turno não tinha modelo)."""
        if self._concluir is None:
            return self.resposta
        try:
            self.resposta = self._concluir(self.texto)
        except OllamaError:
            self._desfazer()
            raise
        return self.resposta

    def _desfazer(self) -> None:
        """Desfaz a pergunta salva, uma única vez (chamar de novo não faz nada)."""
        if self._descartar is not None:
            self._descartar()
            self._descartar = None


class ControladorDeChat:
    """Lógica de todos os chats: recebe o que o usuário faz e devolve um `Turno`."""

    def __init__(
        self,
        gerenciador: GerenciadorDeChats,
        coordenador: Optional[CoordenadorAgente] = None,
    ) -> None:
        self.chats = gerenciador
        self.coordenador = coordenador
        self._pendencias_por_chat: Dict[int, Dict[str, Any]] = {}

    # ---------- estado do chat ----------
    def fase(self, chat_id: int) -> str:
        """Em que ponto o chat está: escolher o modo, configurar (cenário ou personagem) ou conversar."""
        chat = self.chats.repositorio.obter_chat(chat_id)
        if chat.modo is None:
            return FASE_ESCOLHER_MODO
        if chat.modo == MODO_MESTRE and CENARIO not in chat.estado:
            return FASE_CONFIGURAR
        if chat.modo == MODO_JOGADOR and FICHA not in chat.estado:
            return FASE_CONFIGURAR
        return FASE_CONVERSA

    def pendencia_do_chat(self, chat_id: int) -> Optional[Dict[str, Any]]:
        """Devolve o contexto de ação pendente de confirmação para o chat, se houver."""
        return self._pendencias_por_chat.get(chat_id)

    def boas_vindas(self, chat_id: int) -> Optional[MensagemChat]:
        """Mostra o menu de modos em um chat ainda vazio. Não faz nada se o chat já tem mensagens."""
        if self.chats.mensagens(chat_id):
            return None
        return self.chats.registrar(chat_id, PAPEL_ASSISTENTE, MSG_BOAS_VINDAS, TIPO_AVISO)

    # ---------- mensagem do usuário ----------
    def enviar(self, chat_id: int, texto: str) -> Turno:
        """Trata uma mensagem do usuário de acordo com a fase do chat e o modo, e devolve o turno."""
        texto = texto.strip()
        if not texto:
            raise ValueError("A mensagem está vazia.")
        chat = self.chats.repositorio.obter_chat(chat_id)
        fase = self.fase(chat_id)
        comando = ler_comando(texto)

        if comando == "/ajuda":
            return self._local(chat_id, (PAPEL_USUARIO, texto, TIPO_AVISO), (PAPEL_ASSISTENTE, AJUDA_CHAT, TIPO_AJUDA))
        if fase == FASE_ESCOLHER_MODO:
            return self._primeira_mensagem(chat, texto)
        if fase == FASE_CONFIGURAR:
            return self._local(chat_id, (PAPEL_ASSISTENTE, "Termine a configuração acima para começarmos.", TIPO_AVISO))
        if comando == "/feedback":
            return self.feedback(chat_id)
        if comando:
            return self._comando_de_modo(chat, texto, comando)

        if self.coordenador is not None and self._deve_usar_agente(chat, texto):
            return self._turno_agente(chat, texto)

        if chat.modo == MODO_ASSISTENTE:
            return self._assistente(chat, texto)
        if chat.modo == MODO_MESTRE:
            return self._mestre(chat, texto)
        return self._jogador(chat, texto)

    def confirmar_acao(self, chat_id: int, confirmado: bool) -> Turno:
        """Resolve a confirmação humana pendente no chat e continua o turno do agente."""
        if self.coordenador is None:
            raise ValueError("O coordenador do agente não está configurado.")
        pendencia = self._pendencias_por_chat.pop(chat_id, None)
        if pendencia is None:
            raise ValueError("Não há ação pendente de confirmação neste chat.")

        chat = self.chats.repositorio.obter_chat(chat_id)
        mensagens = self.chats.mensagens(chat_id)
        estado = self.chats.estado(chat_id)

        try:
            resposta_ui = self.coordenador.confirmar_acao(
                pendente=pendencia["pendente"],
                confirmado=confirmado,
                mensagem_usuario=pendencia["mensagem_usuario"],
                historico=mensagens,
                estado_sessao=estado,
                trajetoria_anterior=pendencia.get("trajetoria"),
                chat_id=chat_id,
                modo=chat.modo,
            )
        except Exception:
            self._pendencias_por_chat[chat_id] = pendencia
            raise

        return self._persistir_resposta_agente(chat, pendencia["mensagem_usuario"], resposta_ui)

    def _deve_usar_agente(self, chat: Chat, texto: str) -> bool:
        """Usa o laço agêntico no modo Assistente ou quando há pedido explícito de ferramenta/rascunho/dados."""
        if self.coordenador is None:
            return False
        if chat.modo == MODO_ASSISTENTE:
            return True
        norm = normalizar(texto)
        gatilhos = ("rascunho", "salvar", "gravar", "anotar sessao", "rolar ", "role ")
        return any(g in norm for g in gatilhos)

    def _turno_agente(self, chat: Chat, texto: str) -> Turno:
        """Executa o turno pelo CoordenadorAgente, pausando se houver confirmação humana pendente."""
        assert self.coordenador is not None
        mensagens = self.chats.mensagens(chat.id)
        estado = self.chats.estado(chat.id)
        usuario = self.chats.registrar(chat.id, PAPEL_USUARIO, texto)

        try:
            resposta_ui = self.coordenador.rodar_turno(
                mensagem_usuario=texto,
                historico=mensagens,
                estado_sessao=estado,
                chat_id=chat.id,
                modo=chat.modo,
            )
        except BaseVaziaError as e:
            self.chats.descartar(usuario)
            return self._local(chat.id, (PAPEL_USUARIO, texto, TIPO_AVISO), (PAPEL_ASSISTENTE, str(e), TIPO_AVISO))
        except (RPGAssistantError, ImportError):
            self.chats.descartar(usuario)
            raise
        except Exception as e:
            self.chats.descartar(usuario)
            logger.warning("Falha ao executar turno com o agente: %s", e, exc_info=True)
            if isinstance(e, OllamaError):
                raise
            raise OllamaError(f"{_MSG_FALHA_AGENTE} ({type(e).__name__}: {e})") from e

        self.chats.titulo_automatico(chat.id, texto)
        return self._persistir_resposta_agente(chat, texto, resposta_ui, usuario_salvo=usuario)

    def _persistir_resposta_agente(
        self,
        chat: Chat,
        mensagem_usuario: str,
        resposta_ui: RespostaTurnoUI,
        usuario_salvo: Optional[MensagemChat] = None,
    ) -> Turno:
        """Salva o pedido de confirmação ou a resposta final do agente no histórico do chat."""
        salvas: List[MensagemChat] = [usuario_salvo] if usuario_salvo is not None else []
        extras = {
            "trajetoria": resposta_ui.texto_trajetoria,
            "aguardando_confirmacao": resposta_ui.aguardando_confirmacao,
        }

        if resposta_ui.aguardando_confirmacao and resposta_ui.acao_pendente is not None:
            self._pendencias_por_chat[chat.id] = {
                "pendente": resposta_ui.acao_pendente,
                "mensagem_usuario": mensagem_usuario,
                "trajetoria": resposta_ui.trajetoria,
            }
            conteudo_aviso = (resposta_ui.texto_principal or "").strip() or (
                f"Confirma a ação '{resposta_ui.acao_pendente.ferramenta}'?"
            )
            aviso = self.chats.registrar(
                chat.id,
                PAPEL_SISTEMA,
                conteudo_aviso,
                TIPO_AVISO,
                extras=extras,
            )
            salvas.append(aviso)
            return Turno(salvas=salvas, resposta_agente=resposta_ui)

        conteudo_resposta = (resposta_ui.texto_principal or "").strip() or _MSG_FALHA_AGENTE
        msg_assistente = self.chats.registrar(
            chat.id,
            PAPEL_ASSISTENTE,
            conteudo_resposta,
            extras=extras,
        )
        salvas.append(msg_assistente)
        return Turno(salvas=salvas, resposta_agente=resposta_ui)

    def _comando_de_modo(self, chat: Chat, texto: str, comando: str) -> Turno:
        """Comandos como /mestre dentro de um chat: o modo não muda, então só explica (ou mostra a ajuda)."""
        novo = {"/assistente": MODO_ASSISTENTE, "/mestre": MODO_MESTRE, "/jogador": MODO_JOGADOR}.get(comando)
        if novo is None:
            return self._local(chat.id, (PAPEL_USUARIO, texto, TIPO_AVISO), (PAPEL_ASSISTENTE, AJUDA_CHAT, TIPO_AJUDA))
        if novo == chat.modo:
            aviso = f"Este chat já está no modo {ROTULOS_MODO[novo]}."
        else:
            aviso = (f"Este chat está no modo {ROTULOS_MODO[chat.modo]} e não muda de modo. "
                     "Para usar outro modo, abra um novo chat.")
        return self._local(chat.id, (PAPEL_USUARIO, texto, TIPO_AVISO), (PAPEL_ASSISTENTE, aviso, TIPO_AVISO))

    def _primeira_mensagem(self, chat: Chat, texto: str) -> Turno:
        """Primeira mensagem de um chat novo: define o modo (ou repete as opções, se não deu para entender)."""
        escolha = escolher_modo(texto)
        if escolha.ajuda:
            return self._local(chat.id, (PAPEL_USUARIO, texto, TIPO_AVISO), (PAPEL_ASSISTENTE, MSG_BOAS_VINDAS, TIPO_AVISO))
        if escolha.modo is None:
            return self._local(chat.id, (PAPEL_USUARIO, texto, TIPO_AVISO), (PAPEL_ASSISTENTE, MSG_REPETIR, TIPO_AVISO))

        self.chats.definir_modo(chat.id, escolha.modo)
        if escolha.pergunta:
            chat_atualizado = self.chats.repositorio.obter_chat(chat.id)
            if self.coordenador is not None and self._deve_usar_agente(chat_atualizado, texto):
                return self._turno_agente(chat_atualizado, texto)
            return self._assistente(chat_atualizado, texto)
        return self._local(chat.id, (PAPEL_USUARIO, texto, TIPO_AVISO),
                           (PAPEL_ASSISTENTE, _MSG_MODO_ATIVADO[escolha.modo], TIPO_AVISO))

    # ---------- Assistente: só as fontes da conversa ----------
    def _assistente(self, chat: Chat, texto: str) -> Turno:
        """Pergunta de regras/lore: busca nas fontes da conversa, recusa se não for relevante e, se passar, responde em streaming."""
        historico = self.chats.historico_para_llm(chat.id)
        try:
            consulta = assistente.preparar(texto, historico, chat_id=chat.id)
        except BaseVaziaError as e:
            return self._local(chat.id, (PAPEL_USUARIO, texto, TIPO_AVISO), (PAPEL_ASSISTENTE, str(e), TIPO_AVISO))
        except RPGAssistantError:
            raise
        except ImportError:
            raise
        except Exception as e:
            logger.warning("Falha ao consultar as fontes para o Assistente: %s", e, exc_info=True)
            raise BuscaNosLivrosError(
                f"Não consegui consultar as fontes agora ({type(e).__name__}: {e}). "
                "Confira a instalação com: python -m rpgassistant.diagnostico"
            ) from e

        self.chats.titulo_automatico(chat.id, texto)
        if consulta.recusada:
            return self._recusa(chat.id, texto, {"recusada": True, "metricas": consulta.motivo_recusa})

        usuario = self.chats.registrar(chat.id, PAPEL_USUARIO, texto)
        with self._desfazer_pergunta_se_falhar(usuario):
            stream = assistente.iniciar_stream(consulta)

        def concluir(bruto: str) -> MensagemChat:
            if not bruto.strip():
                raise OllamaError("O modelo não devolveu texto. Tente de novo.")
            if policy.eh_recusa_do_modelo(bruto):
                self.chats.descartar(usuario)
                return self._recusa(chat.id, texto, {"recusada": True, "metricas": "O modelo não encontrou a resposta nos trechos."}).salvas[-1]
            metricas = assistente.formatar_metricas(stream.prompt_tokens, stream.completion_tokens,
                                                    consulta.consulta_busca, texto)
            return self.chats.registrar(chat.id, PAPEL_ASSISTENTE, bruto.strip(),
                                        extras={"fontes": consulta.fontes, "metricas": metricas})

        return Turno([usuario], stream.tokens, concluir, lambda: self.chats.descartar(usuario), policy.texto_visivel)

    def _recusa(self, chat_id: int, pergunta: str, extras: dict) -> Turno:
        """A pergunta e a recusa ficam no chat, mas fora do histórico enviado ao modelo."""
        return self._local(chat_id, (PAPEL_USUARIO, pergunta, TIPO_AVISO),
                           (PAPEL_ASSISTENTE, policy.RECUSA, TIPO_AVISO, extras))

    # ---------- Mestre ----------
    def configurar_mestre(self, chat_id: int, cenario: str, personagem: str = "") -> Turno:
        """Abre a aventura: o Mestre narra a cena inicial. Nada é salvo se o modelo falhar."""
        self._exigir_configuracao(chat_id, MODO_MESTRE)
        cenario = cenario.strip()
        if not cenario:
            raise ValueError("Escolha ou descreva um cenário para a aventura.")
        personagem = personagem.strip() or mestre.FICHA_GENERICA
        pedido = (f"Quero começar a aventura no cenário '{cenario}' com meu personagem '{personagem}'. "
                  "Dê a introdução imersiva e faça a primeira pergunta de ação.")
        stream, fontes = mestre.run_master_turn_stream(pedido, cenario, personagem, [], "", chat_id=chat_id)

        def concluir(bruto: str) -> MensagemChat:
            fala, estado = mestre.extrair_estado(bruto, "")
            if not fala.strip():
                raise OllamaError("O modelo não devolveu texto. Tente de novo.")
            self.chats.atualizar_estado(chat_id, **{CENARIO: cenario, PERSONAGEM: personagem, ESTADO_COMBATE: estado})
            self.chats.titulo_automatico(chat_id, cenario)
            self.chats.registrar(chat_id, PAPEL_SISTEMA, f"🗺️ Nova aventura: {cenario}, com {personagem}.", TIPO_AVISO)
            return self.chats.registrar(chat_id, PAPEL_ASSISTENTE, fala, extras={"estado": estado, "fontes": fontes})

        return Turno(None, stream.tokens, concluir, None, mestre.ocultar_linha_estado)

    def _mestre(self, chat: Chat, texto: str) -> Turno:
        """Ação do jogador na aventura: o Mestre narra a resposta e atualiza o estado de combate."""
        estado = self.chats.estado(chat.id)
        historico = self.chats.historico_para_llm(chat.id)
        usuario = self.chats.registrar(chat.id, PAPEL_USUARIO, texto)
        with self._desfazer_pergunta_se_falhar(usuario):
            stream, fontes = mestre.run_master_turn_stream(
                texto,
                estado[CENARIO],
                estado[PERSONAGEM],
                historico,
                estado.get(ESTADO_COMBATE, ""),
                chat_id=chat.id,
            )

        def concluir(bruto: str) -> MensagemChat:
            fala, novo_estado = mestre.extrair_estado(bruto, estado.get(ESTADO_COMBATE, ""))
            if not fala.strip():
                raise OllamaError("O modelo não devolveu texto. Tente de novo.")
            self.chats.atualizar_estado(chat.id, **{ESTADO_COMBATE: novo_estado})
            return self.chats.registrar(chat.id, PAPEL_ASSISTENTE, fala, extras={"estado": novo_estado, "fontes": fontes})

        return Turno([usuario], stream.tokens, concluir, lambda: self.chats.descartar(usuario), mestre.ocultar_linha_estado)

    # ---------- Jogador ----------
    def configurar_jogador(self, chat_id: int, nome: str, descricao: str, arquetipo: str,
                           arquetipo_texto: str = "") -> Turno:
        """Coloca o personagem na mesa. A saudação inicial não usa o modelo."""
        self._exigir_configuracao(chat_id, MODO_JOGADOR)
        self._validar_arquetipo(arquetipo)
        nome = nome.strip() or "Aventureiro"
        self.chats.atualizar_estado(chat_id, **{NOME: nome, FICHA: f"{nome}. {descricao.strip()}".strip(),
                                                ARQUETIPO: arquetipo, ARQUETIPO_TEXTO: arquetipo_texto})
        self.chats.titulo_automatico(chat_id, f"{nome} (jogador IA)")
        aviso = self.chats.registrar(chat_id, PAPEL_SISTEMA, f"⚔️ Novo personagem na mesa: {nome} (perfil {arquetipo}).", TIPO_AVISO)
        saudacao = self.chats.registrar(chat_id, PAPEL_ASSISTENTE, jogador.saudacao_inicial(nome, arquetipo))
        return Turno([aviso, saudacao])

    def trocar_arquetipo(self, chat_id: int, arquetipo: str, arquetipo_texto: str = "") -> MensagemChat:
        """Troca o perfil do jogador no meio da sessão, sem perder o histórico."""
        self._validar_arquetipo(arquetipo)
        if self.fase(chat_id) != FASE_CONVERSA or self.chats.repositorio.obter_chat(chat_id).modo != MODO_JOGADOR:
            raise ValueError("O perfil só pode ser trocado em um chat do modo Jogador já configurado.")
        self.chats.atualizar_estado(chat_id, **{ARQUETIPO: arquetipo, ARQUETIPO_TEXTO: arquetipo_texto})
        return self.chats.registrar(chat_id, PAPEL_SISTEMA, f"🔄 Perfil de jogador alterado para {arquetipo}.", TIPO_AVISO)

    def _jogador(self, chat: Chat, texto: str) -> Turno:
        """Narração do usuário (o Mestre): a IA responde como o personagem, em streaming."""
        estado = self.chats.estado(chat.id)
        historico = self.chats.historico_para_llm(chat.id)
        usuario = self.chats.registrar(chat.id, PAPEL_USUARIO, texto)

        with self._desfazer_pergunta_se_falhar(usuario):
            stream = jogador.run_player_simulator_turn_stream(
                texto, estado[FICHA], historico, estado.get(ARQUETIPO, jogador.ARQUETIPOS_DISPONIVEIS[0]),
                estado.get(ARQUETIPO_TEXTO, ""))

        def concluir(_acumulado: str) -> MensagemChat:
            fala = stream.texto.strip()
            if not fala:
                raise OllamaError("O modelo não devolveu texto. Tente de novo.")
            return self.chats.registrar(chat.id, PAPEL_ASSISTENTE, fala)

        return Turno([usuario], stream.tokens, concluir, lambda: self.chats.descartar(usuario),
                     lambda _acumulado: stream.texto)

    def feedback(self, chat_id: int) -> Turno:
        """UC09: a IA sai do personagem e analisa a condução do Mestre (o usuário), em streaming."""
        chat = self.chats.repositorio.obter_chat(chat_id)
        if chat.modo != MODO_JOGADOR or self.fase(chat_id) != FASE_CONVERSA:
            return self._local(chat_id, (PAPEL_ASSISTENTE, "O feedback só está disponível no modo Jogador, com um personagem em jogo.", TIPO_AVISO))
        historico = self.chats.historico_para_llm(chat_id)
        if not jogador.historico_suficiente(historico):
            return self._local(chat_id, (PAPEL_ASSISTENTE, jogador.AVISO_HISTORICO_CURTO, TIPO_AJUDA))

        stream = jogador.iniciar_feedback_stream(historico)

        def concluir(bruto: str) -> MensagemChat:
            if not bruto.strip():
                raise OllamaError("O modelo não devolveu texto. Tente de novo.")
            return self.chats.registrar(chat_id, PAPEL_SISTEMA, bruto.strip(), TIPO_FEEDBACK)

        return Turno(None, stream.tokens, concluir)

    # ---------- internos ----------
    @contextmanager
    def _desfazer_pergunta_se_falhar(self, usuario: MensagemChat) -> Iterator[None]:
        try:
            yield
        except Exception:
            self.chats.descartar(usuario)
            raise

    def _local(self, chat_id: int, *mensagens: tuple) -> Turno:
        salvas = [self.chats.registrar(chat_id, papel, texto, tipo, (resto[0] if resto else None))
                  for papel, texto, tipo, *resto in mensagens]
        return Turno(salvas)

    def _exigir_configuracao(self, chat_id: int, modo: str) -> None:
        chat = self.chats.repositorio.obter_chat(chat_id)
        if chat.modo != modo:
            raise ModoJaDefinidoError(f"Este chat não está no modo {ROTULOS_MODO[modo]}.")
        if self.fase(chat_id) != FASE_CONFIGURAR:
            raise ValueError("Este chat já está configurado.")

    @staticmethod
    def _validar_arquetipo(arquetipo: str) -> None:
        if arquetipo not in jogador.ARQUETIPOS_DISPONIVEIS:
            raise ValueError(f"Perfil inválido: {arquetipo!r} (use um de {', '.join(jogador.ARQUETIPOS_DISPONIVEIS)}).")
