"""Declara as ferramentas para o modelo e despacha as chamadas dele."""
from __future__ import annotations

import asyncio
from typing import Any, Callable

from ..config import POSES
from ..expressoes import Estado, MaquinaExpressoes
from ..memoria import Memoria
from . import nivel1
from .comando import Confirmador, Pedido, bloqueado, executar_comando
from .executor import Executor

EMOCOES = [p for p in POSES if p not in ("parada", "ouvindo", "pensando", "falando", "perguntando",
                                          "dormindo", "bocejando")]


def _decl(nome: str, descricao: str, props: dict | None = None, obrig: list[str] | None = None) -> dict:
    return {"name": nome, "description": descricao,
            "parameters": {"type": "object", "properties": props or {}, "required": obrig or []}}


def _enum(desc: str, valores: list[str]) -> dict:
    return {"type": "string", "description": desc, "enum": valores}


DECLARACOES = [
    _decl("abrir_app", "Abre um aplicativo instalado pelo nome (ex.: Spotify, Firefox, Arquivos).",
          {"nome": {"type": "string", "description": "nome do app"}}, ["nome"]),
    _decl("musica", "Controla o player de música/vídeo que estiver tocando.",
          {"acao": _enum("o que fazer", ["tocar_pausar", "proxima", "anterior", "o_que_toca"])}, ["acao"]),
    _decl("volume", "Muda o volume do som (0 a 100) ou deixa mudo / tira do mudo.",
          {"nivel": {"type": "integer", "description": "0 a 100"},
           "mudo": {"type": "boolean", "description": "true para mudo, false para voltar o som"}}),
    _decl("wallpaper", "Troca o papel de parede: aleatório, ou abre o seletor para ele escolher.",
          {"acao": _enum("como trocar", ["aleatorio", "escolher"])}, ["acao"]),
    _decl("janela", "Mexe em janelas e áreas de trabalho do Hyprland.",
          {"acao": _enum("o que fazer", ["ir_workspace", "mover_para_workspace", "fechar", "tela_cheia"]),
           "alvo": {"type": "string", "description": "número do workspace, quando a ação pedir"}}, ["acao"]),
    _decl("modo_jogo", "Liga ou desliga o modo jogo (desempenho, sem animações)."),
    _decl("notificacoes", "Controla as notificações.",
          {"acao": _enum("o que fazer", ["painel", "limpar", "nao_perturbe"])}, ["acao"]),
    _decl("bloquear_tela", "Bloqueia a tela."),
    _decl("info", "Consulta hora, data ou bateria.",
          {"tipo": _enum("o que consultar", ["hora", "data", "bateria"])}, ["tipo"]),
    _decl("executar_comando",
          "Roda um comando de terminal (bash) como o usuário. Só use se nenhuma outra ferramenta resolver. "
          "Ele precisa confirmar num botão; nunca use sudo.",
          {"comando": {"type": "string", "description": "comando bash exato"},
           "motivo": {"type": "string", "description": "por que, em poucas palavras, para ele decidir"}},
          ["comando", "motivo"]),
    _decl("expressao", "Muda sua expressão no mascote conforme sua emoção agora.",
          {"nome": _enum("emoção", EMOCOES)}, ["nome"]),
    _decl("lembrar", "Guarda um fato sobre ele para as próximas conversas (apelido, preferência…).",
          {"fato": {"type": "string", "description": "fato curto, ex.: 'quer ser chamado de X'"}}, ["fato"]),
    _decl("esquecer", "Apaga da memória o fato mais parecido com o trecho.",
          {"trecho": {"type": "string"}}, ["trecho"]),
]


class Registro:
    def __init__(self, ex: Executor, confirmador: Confirmador, memoria: Memoria,
                 expressoes: MaquinaExpressoes):
        self.ex, self.confirmador = ex, confirmador
        self.memoria, self.expressoes = memoria, expressoes
        self.pendente: Pedido | None = None
        ex_ = ex
        self.handlers: dict[str, Callable[..., dict]] = {
            "abrir_app": lambda nome: nivel1.abrir_app(nome, ex_),
            "musica": lambda acao: nivel1.musica(acao, ex_),
            "volume": lambda nivel=None, mudo=None: nivel1.volume(
                None if nivel is None else int(nivel), mudo, ex=ex_),
            "wallpaper": lambda acao: nivel1.wallpaper(acao, ex_),
            "janela": lambda acao, alvo="": nivel1.janela(acao, str(alvo), ex_),
            "modo_jogo": lambda: nivel1.modo_jogo(ex_),
            "notificacoes": lambda acao: nivel1.notificacoes(acao, ex_),
            "bloquear_tela": lambda: nivel1.bloquear_tela(ex_),
            "info": lambda tipo: nivel1.info(tipo),
            "executar_comando": self._comando,
            "expressao": self._expressao,
            "lembrar": self._lembrar,
            "esquecer": self._esquecer,
        }

    def declaracoes(self) -> list[dict]:
        return DECLARACOES

    async def chamar(self, nome: str, args: dict[str, Any]) -> dict:
        h = self.handlers.get(nome)
        if h is None:
            out = {"ok": False, "erro": f"ferramenta desconhecida: {nome}"}
        else:
            try:
                if nome == "executar_comando" and not bloqueado(str(args.get("comando", ""))):
                    self.expressoes.ao_estado(Estado.PERGUNTANDO)
                if nome in ("expressao", "lembrar", "esquecer"):
                    out = h(**args)
                else:
                    out = await asyncio.to_thread(h, **args)
            except Exception as e:  # argumentos errados do modelo, etc.
                out = {"ok": False, "erro": f"{type(e).__name__}: {e}"}
            finally:
                if nome == "executar_comando" and self.expressoes.estado is Estado.PERGUNTANDO:
                    self.expressoes.ao_estado(Estado.PENSANDO)
        if not out.get("ok") and not out.get("cancelado"):
            self.expressoes.ao_falha()
        return out

    def cancelar_pendente(self) -> bool:
        p = self.pendente
        if p is None:
            return False
        p.cancelar()
        return True

    # -- handlers internos -------------------------------------------------
    def _comando(self, comando: str, motivo: str) -> dict:
        registro = self

        class _Espiao:
            def pedir(self, c: str, m: str) -> Pedido:
                registro.pendente = registro.confirmador.pedir(c, m)
                return registro.pendente

        try:
            return executar_comando(comando, motivo, _Espiao(), self.ex)
        finally:
            self.pendente = None

    def _expressao(self, nome: str) -> dict:
        if nome not in POSES:
            return {"ok": False, "erro": f"expressão desconhecida: {nome}"}
        self.expressoes.ao_emocao(nome)
        return {"ok": True}

    def _lembrar(self, fato: str) -> dict:
        self.memoria.lembrar(fato)
        return {"ok": True}

    def _esquecer(self, trecho: str) -> dict:
        f = self.memoria.esquecer(trecho)
        return {"ok": f is not None, "esquecido": f} if f else {"ok": False, "erro": "não achei nada parecido"}
