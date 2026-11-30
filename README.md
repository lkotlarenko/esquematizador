# Esquematizador de Receitas ♡

Aplicativo para computador que transforma um e-mail com links de vídeos de receitas do YouTube em documentos do Word prontos para editar. Ele busca a descrição de cada vídeo, separa a lista de ingredientes com ajuda de inteligência artificial, mostra tudo lado a lado para você conferir e cria um documento por receita.

> Um guia completo, passo a passo, chega na próxima versão.

## Como abrir (Windows)

1. Extraia o arquivo ZIP inteiro em uma pasta.
2. Dê dois cliques em **Abrir.bat**. Na primeira vez, o programa se prepara sozinho (pode levar alguns minutos).
3. Um guia de boas-vindas pede seu nome, seu perfil de divulgação (opcional), as chaves do YouTube e da Groq e a pasta para salvar os documentos.
4. No final do guia, marque **Criar atalho na Área de Trabalho** para abrir o programa com um clique daqui em diante.

Linux/macOS: instale Python 3.10+ com Tk e rode `bash run.sh`.

## Onde ficam seus ajustes

Tudo o que você configura (nome, perfil, pasta, chaves) é salvo **só no seu computador**, em um arquivo gerenciado pelo próprio aplicativo. Para mudar algo, use o botão **Configurações**. Não é preciso editar nenhum arquivo.

- Windows: `%APPDATA%\EsquematizadorReceitas\config.json`
- Linux/macOS: `~/.config/EsquematizadorReceitas/config.json`

Instalações antigas são atualizadas automaticamente na primeira abertura.

---

## Desenvolvimento

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-transcricao.txt
.venv/bin/python -m unittest discover -s tests -t .
.venv/bin/python scripts/build.py   # gera dist/esquematizador.pyz e o ZIP
```

- `config.example.json` mostra a estrutura da configuração, só com exemplos.
- `ESQUEMATIZADOR_HOME=/alguma/pasta` usa outra pasta de dados (útil para testes).
- Os testes gráficos (`tests/gui_*.py`) precisam de uma tela (ou `xvfb-run -a python -m tests.gui_smoke`).
