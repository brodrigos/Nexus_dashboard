# Nexus Hub

**Nexus Hub** é um dashboard local e aplicativo desktop para centralizar projetos, servidores, arquivos HTML locais, protocolos personalizados (`vscode://`, `ssh://`, etc.) e comandos de inicialização com acesso rápido e janela embutida (`iframe`).

---

## Principais Funcionalidades

### 1. Aplicativo Desktop Nativo (`pywebview`) e Servidor HTTP Local
- Abre como janela desktop nativa usando `pywebview` (com motor WebView2 no Windows, sem depender de abrir um navegador externo).
- Inicia um servidor HTTP embutido em `127.0.0.1` buscando automaticamente uma porta disponível a partir da `8765`.
- Detecta automaticamente o arquivo HTML principal da pasta (`nexus-hub.html`, `nexus_hub.html`, `index.html` ou o primeiro `.html` disponível).
- Possui fallback automático para modo servidor HTTP contínuo caso `pywebview` não esteja disponível.

### 2. Inicialização Silenciosa (Headless) e Diagnóstico via `.bat`
- **`start-nexus-hub-headless.bat`**: inicia o `server.py` em segundo plano sem exibir janela de terminal (priorizando `pythonw.exe` e, se necessário, executando oculto via `WScript.Shell` / VBScript).
- **`start-nexus-hub.bat`**: abre o servidor em janela própria para visualização de logs/erros, aguarda a porta responder e auxilia no diagnóstico de inicialização.

### 3. Gerenciamento Completo de Atalhos
- **Criar, Editar e Excluir** atalhos com modal dedicado e confirmação de segurança.
- **Personalização Visual**:
  - Ícones **SVG** pré-configurados (servidores, terminal, código, banco de dados, CPU, nuvem, rede, etc.).
  - **Emoji ou Sigla** customizada (até 4 caracteres) ou atalhos rápidos.
  - **URL de Imagem** externa com fallback automático em caso de falha de carregamento.
  - **Cores de destaque** (`Azul Céu`, `Índigo`, `Esmeralda`, `Âmbar`, `Rosa`, `Violeta`) com brilho reativo ao cursor e prévia ao vivo.
- **Organização, Busca e Filtros**:
  - Categorização por ambiente/tipo (ex.: `Localhost`, `Servidor`, `Editor`, `Ferramentas`).
  - Busca instantânea por nome, descrição, URL, porta, comando ou diretório (atalho de teclado `/` para focar a busca).
  - Menu superior recolhível com painel de ações e indicador de status de sincronização.

### 4. Quatro Modos de Execução de Atalhos
1. **Abrir em Nova Aba (`new_tab`)**: abre URLs, servidores ou arquivos locais (`C:\...` ou `file:///...`) em nova aba, adicionando argumentos extras quando informados.
2. **Abrir em Janela Embutida (`embedded_modal`)**: exibe o destino dentro de um modal com `<iframe>`, botão para abrir em nova aba e fechamento rápido.
3. **Protocolo Personalizado (`custom_protocol`)**: aciona URIs customizadas no sistema (como `vscode://`, `rdp://`, `ssh://`, etc.).
4. **Comando de Inicialização (`launch_command`)**:
   - Envia o comando para `/api/run-command`, executando-o no diretório de trabalho (`workingDir`) escolhido **com terminal oculto** (`CREATE_NO_WINDOW` no Windows).
   - Copia o comando para a área de transferência como apoio.
   - Se uma **URL do App / Servidor** for configurada no atalho, aguarda o endpoint responder e abre a interface automaticamente dentro do **modal embutido (`iframe`)**.

### 5. Suporte a Arquivos Locais Sem Bloqueio (`/local-file`)
- Quando acessado via HTTP (`http://127.0.0.1:...`), caminhos locais do Windows (`C:\...`) e URIs `file:///` são servidos pela rota `/local-file?path=...`, evitando bloqueios de segurança de `file://` a partir de origens HTTP.
- Reescreve automaticamente referências relativas (`href` e `src`) em arquivos HTML locais para que CSS, scripts e imagens locais também carreguem pela rota `/local-file`.

### 6. Persistência Dupla, Importação e Exportação
- **Persistência em arquivo (`nexus-hub-data.json`)** via endpoints `GET` e `POST` em `/api/storage`, sincronizada com o `localStorage` do navegador (`nexus_hub_shortcuts_v1`).
- **Exportar / Importar JSON** para backup ou migração de atalhos entre máquinas/pastas.
- **Restaurar Exemplos** para recarregar os atalhos iniciais padrão.

---

## Estrutura de Arquivos

```text
Nexus_dashboard/
├── server.py                    # Servidor HTTP, rotas API (/api/storage, /api/run-command, /local-file) e janela pywebview
├── nexus-hub.html               # Interface web do dashboard, modais, filtros e lógica de execução
├── nexus-hub-data.json          # Arquivo JSON gerado/atualizado automaticamente com os atalhos salvos
├── start-nexus-hub-headless.bat # Inicia o server.py em segundo plano sem janela de console
└── start-nexus-hub.bat          # Inicia o server.py com terminal visível para diagnóstico
```

---

## Como Executar

### Pré-requisitos
- **Python 3.10+** instalado e disponível no `PATH`.
- **Node.js** (opcional, necessário apenas se algum atalho executar comandos `node ...` ou `npm ...`).
- `pywebview` (instalado automaticamente pelo `server.py` caso ainda não esteja presente, ou manualmente via `pip install pywebview`).

### Iniciar em modo headless (recomendado no dia a dia)
Execute o arquivo:

```bat
start-nexus-hub-headless.bat
```

### Iniciar manualmente pelo terminal
```bash
python server.py
```

---

## Endpoints da API Local (`server.py`)

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `GET` | `/api/storage` | Retorna a lista de atalhos armazenada em `nexus-hub-data.json`. |
| `POST` | `/api/storage` | Salva a lista atualizada de atalhos em `nexus-hub-data.json`. |
| `GET` | `/local-file` | Serve arquivos locais do disco e reescreve assets relativos de arquivos HTML. |
| `POST` | `/api/run-command` | Executa um comando no `workingDir` informado em segundo plano (terminal oculto). |
| `POST` | `/api/launch-local` | Abre um arquivo local usando o aplicativo padrão associado no Windows (`os.startfile`). |