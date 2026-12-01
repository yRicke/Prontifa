# Prontifa · Fase 01 — MVP de validação

> **Inteligência em ação.** O menor produto, o maior aprendizado.

MVP da Fase 1 com dois perfis:

- **CEO:** usa o **painel** no computador. É o único que cria tarefas, lança produtos e monta testes. Também ouve as gravações, vê as recusas com o motivo e pode **abrir o relógio** de qualquer funcionário na tela.
- **Funcionário:** só tem o **relógio**, simulado na tela enquanto o hardware não existe. São quatro funções:
  1. **Tarefas:** recebe o que o CEO criou e **aceita** ou **recusa**. Para recusar, precisa dizer o motivo. Depois de aceitar, conclui.
  2. **Conversar:** fala ou digita com o agente de IA (produtos, tarefas, testes).
  3. **Teste:** responde ao questionário sobre a função e vê a nota e o gabarito.
  4. **Gravar:** grava áudio por ação explícita, revisa e envia ao CEO.

Ambiente de teste, **somente dados fictícios**.

## Início rápido (Windows / PowerShell)

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py runserver
```

Abra http://127.0.0.1:8000/. Com `DJANGO_DEBUG=1`, a tela de login lista as contas de teste para entrar com um clique. Senha das contas fictícias: `prontifa-demo` (variável `PRONTIFA_DEMO_PASSWORD`).

| Conta | Perfil | Abre em |
|---|---|---|
| `ceo.tijolao` | CEO — Tijolão (Quirinópolis/GO) | `/painel/` |
| `vendedor.teste`, `bruna.tijolao`, `caio.tijolao` | Funcionário — Tijolão | `/relogio/` |
| `ceo.goldko`, `ceo.agro`, `ceo.autopecas` | CEO das outras empresas de teste | `/painel/` |
| `vendedor.goldko`, `vendedor.agro`, `vendedor.autopecas` | Funcionário | `/relogio/` |

> **Atualizando de uma versão anterior?** O modelo de dados mudou. Apague o `db.sqlite3` (e a pasta `media/`, se existir) e rode `migrate` e `seed_demo` de novo.

## Demonstração

No mesmo navegador só existe uma sessão por endereço. Para ver CEO e funcionário ao mesmo tempo, abra o CEO em `http://localhost:8000` e o funcionário em `http://127.0.0.1:8000`, ou use o celular.

1. **CEO:** em *Tarefas*, fale ou digite *"Peça ao vendedor de teste para conferir a exposição de argamassa até as 10h"*. A IA monta o rascunho; revise e clique em **Confirmar e enviar ao relógio**.
2. **Funcionário (relógio):** o relógio vibra e mostra "1 tarefa nova". Abra **Tarefas** e escolha **Aceitar** ou **Recusar**. Para recusar, escolha ou fale o motivo.
3. **CEO:** a tarefa vai para *Aceitas* ou *Recusadas*, e a recusa aparece com o motivo. Use **Trilha** para ver cada horário.
4. **Teste:** o CEO cria um questionário em *Testes* (ou usa o de exemplo). O funcionário responde em **Teste** e a nota aparece no painel.
5. **Produtos:** o CEO lança um produto em *Produtos*. No relógio, em **Conversar**, pergunte "tem <produto>?": o agente responde com SKU, preço e fonte.
6. **Gravar:** no relógio, toque em **Gravar**, fale, pare, revise e envie. O CEO ouve em *Gravações*.
7. **Abrir relógio (CEO):** o botão no painel (ou o nome do funcionário acima das tarefas) mostra o relógio dele em tempo real, só para leitura.

## Regras de segurança do MVP

- Empresa e perfil são validados no servidor em **toda** leitura e escrita. Um CEO não vê dados de outra empresa, e um funcionário só vê o que é dele.
- Só o CEO cria tarefas, testes e produtos. Só o funcionário aceita, recusa, conclui, responde e grava.
- A recusa exige motivo. Repetir a mesma ação não duplica nada (idempotência), e cada mudança gera evento na trilha.
- O gabarito do teste nunca vai para o relógio antes da resposta, e cada teste é respondido uma vez.
- A gravação só acontece por ação explícita e só é enviada depois de revisada. Ela fica em `media/`, fora da pasta pública, e só o CEO da empresa e o autor acessam o áudio pela API. Não há escuta contínua.
- O agente não inventa preço, estoque nem aplicação: cita a fonte do produto e manda dúvidas técnicas para um humano.

## Arquitetura

Django 5.2 + SQLite + HTML/CSS/JS sem etapa de build.

- `core/models.py`: `Tenant`, `Membership` (CEO/funcionário), `Mission` (tarefa: enviada → aceita/recusada → concluída), `MissionEvent`, `Training` (teste), `Recording` (gravação), `CatalogItem` (produto), `VoiceLog`, `SecurityEvent`.
- `core/services.py`: rascunho de tarefa a partir da fala, consulta a produtos, intenções do agente, validação de testes e métricas. Funciona **sem internet**. Com `OPENAI_API_KEY`, o rascunho usa o provedor, com saída validada e confirmação humana.
- `core/views.py`: páginas e API.
- `templates/watch.html` + `static/watch.js` + `static/watch.css`: o relógio.
- `templates/panel.html` + `static/panel.js`: o painel do CEO.

## Testes

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
```

Cobertura: login e roteamento (funcionário só no relógio), espelho do relógio para o CEO (somente leitura, sem cruzar empresas), isolamento entre empresas, permissões por perfil, CSRF (inclusive token velho), ciclo de tarefa com horários e eventos, recusa com motivo obrigatório, idempotência, testes (sem vazar gabarito, resposta única), gravação (revisão obrigatória, tipo de arquivo, acesso ao áudio), produtos lançados pelo CEO e consultados pelo agente, e escalonamento de pergunta técnica.

## Limites

Protótipo local com **dados fictícios**. As senhas de teste são fixas e o DEBUG mostra atalhos de login: **não publique em rede aberta**. Voz e gravação dependem do navegador, da permissão do microfone e de contexto seguro (localhost/HTTPS). Alguns navegadores processam o reconhecimento de voz em serviços externos. Antes de usar com pessoas reais: base legal, aviso e política de retenção das gravações, revisão jurídica e de privacidade e o aval do responsável.
