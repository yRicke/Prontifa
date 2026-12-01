# Prontifa · Fase 01 — MVP de validação

> **Inteligência em ação.** O menor produto, o maior aprendizado.

MVP da Fase 1 com dois perfis:

- **CEO:** entra com usuário e senha no **painel** para cadastrar funcionários, criar tarefas, enviar treinamentos, lançar produtos, cadastrar PDFs e gerar relatórios. Também ouve as gravações, vê os motivos das recusas e pode abrir o relógio de um funcionário em modo de consulta.
- **Funcionário:** vincula o **relógio** com o código cadastrado pelo CEO. São quatro funções:
  1. **Tarefas:** recebe o que o CEO criou e **aceita** ou **recusa**. Para recusar, precisa dizer o motivo. Depois de aceitar, conclui.
  2. **Conversar:** fala com Ted sobre as próprias tarefas, testes e produtos do catálogo autorizado.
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

Abra http://127.0.0.1:8000/. Com `DJANGO_DEBUG=1`, a tela de login lista os CEOs de teste para entrar com um clique. A senha dessas contas é `prontifa-demo` (variável `PRONTIFA_DEMO_PASSWORD`).

| Conta | Perfil | Abre em |
|---|---|---|
| `ceo.tijolao` | CEO — Tijolão (Quirinópolis/GO) | `/painel/` |
| `ceo.goldko`, `ceo.agro`, `ceo.autopecas` | CEO das outras empresas de teste | `/painel/` |

Para atualizar o banco existente, execute `python manage.py migrate`. A atualização desativa as credenciais antigas, gera códigos para funcionários que estavam sem código e preserva seus históricos. Consulte os códigos na seção **Funcionários**. Se a tela de login local estiver sem as contas de CEO, execute `python manage.py seed_demo`.

## Vincular um relógio

1. No painel do CEO, escolha **Simulador smartwatch** ou **Simulador genérico** para começar uma vinculação em outra aba. Para abrir em outro dispositivo, copie o link da empresa na seção **Funcionários**.
2. Na primeira abertura, a tela de vinculação exibe um código como `ABC1234`. No painel, cadastre o nome do funcionário e esse código. A tela inicial abre automaticamente quando o cadastro for salvo.
3. Se o funcionário já tem um código, escolha **Código existente**, digite-o e toque em **Salvar**. **Gerar novo código** volta à tela inicial com outro código.

O código é salvo em maiúsculas e identifica um único funcionário dentro da empresa. O link enviado pelo CEO identifica a empresa. Se o mesmo código existir em mais de uma empresa, use esse link. Guarde o código como credencial de acesso ao relógio.

O **Simulador smartwatch** está em `/relogio/simulador_smartwatch/` e usa a moldura do relógio. O **Simulador genérico** está em `/relogio/simulador_generico/` e adapta a interface à largura da tela. Ambos mantêm sessões próprias, deixam **Tarefas** e **Aprender** bloqueados e exibem **Conversar** e **Gravar**. **Gravar** precisa das duas integrações configuradas e salva apenas a transcrição. Links antigos para `/relogio/simulador/` encaminham para o smartwatch. [Guia de migração dos simuladores](docs/migracao-simuladores.md)

## IA e voz ao vivo

Crie uma chave em um projeto no nível gratuito do [Google AI Studio](https://aistudio.google.com/apikey) e configure `GEMINI_API_KEY` no `.env`. Reinicie o servidor. Por padrão, o `gemini-3.5-flash-lite` estrutura tarefas e gera treinamentos, e o `gemini-3.5-transcribe-live` produz transcrições parciais e finais em português via WebSocket. O navegador recebe um token de uso único para a sessão de voz. Os limites dependem do projeto. Consulte os [preços](https://aistudio.google.com/docs/pricing) e as [cotas](https://aistudio.google.com/docs/rate-limits).

Use somente dados fictícios no nível gratuito. O Google pode usar os dados enviados para melhorar os produtos. Para gerar um treinamento, o servidor envia a orientação, um resumo das demandas do funcionário, as métricas do último relatório disponível para ele e trechos relevantes dos PDFs da empresa. [Termos de uso do Gemini](https://aistudio.google.com/docs/terms#data-use-unpaid)

Sem a chave, o painel continua aceitando tarefas com rascunho revisável e testes manuais. O reconhecimento de voz do navegador permanece disponível para ditado e gravação quando houver suporte. Relatórios e cadastro de PDFs funcionam sem IA.

## Ted no relógio

Ao abrir **Conversar**, Ted ativa o microfone assim que o navegador permite. Enquanto ouve, ele aparece com a mão junto ao ouvido e a luz fica mais intensa e fixa. Ao responder em português, ele aparece com o megafone e a luz pulsa no ritmo indicado pela voz do navegador. Ted volta a ouvir ao terminar. O microfone pausa ao sair ou ocultar a aba, e também pode ser pausado pelo botão da conversa.

- **Perfil operacional:** o funcionário conversa pelo relógio. Ted usa as tarefas e testes atribuídos a esse funcionário e o catálogo autorizado da empresa.
- **Perfil estratégico:** o CEO abre **Conversar com Ted** no painel. Ted resume indicadores da própria empresa, como equipe ativa, andamento das tarefas e treinamentos.

O protótipo usa reconhecimento e síntese de voz do navegador e respostas demonstrativas baseadas em regras. A escolha de fornecedor e modelos fica em aberto. O Prontifa recebe a transcrição final, que entra no registro de conversas, sem salvar arquivo de áudio do Ted. A disponibilidade da voz e o processamento da fala dependem do navegador. Se a reprodução exigir um toque, use **Ouvir resposta**.

## Demonstração

Cadastre e vincule o funcionário antes de testar tarefas e treinamentos pelo relógio em `/relogio/`. Use o nome cadastrado nos exemplos abaixo.

1. **CEO:** em *Tarefas*, digite *"Peça ao vendedor de teste para conferir a exposição de argamassa até as 10h"* para revisar um rascunho. Com Gemini configurado, clique no microfone, diga *"Bruna tem que conferir a exposição de argamassa"* e clique novamente para delegar. O envio automático exige que o nome transcrito corresponda a um único funcionário ativo da empresa.
2. **Funcionário (relógio):** o relógio vibra e mostra "1 tarefa nova". Abra **Tarefas** e escolha **Aceitar** ou **Recusar**. Para recusar, escolha ou fale o motivo.
3. **CEO:** a tarefa vai para *Aceitas* ou *Recusadas*, e a recusa aparece com o motivo. Use **Trilha** para ver cada horário.
4. **Treinamento:** selecione o funcionário e escreva o que ele precisa praticar. Também é possível citar o nome na orientação digitada ou ditar *"Bruna precisa melhorar a conferência das etiquetas de argamassa"*. O treinamento com orientações e perguntas aparece em **Teste** no relógio. A nota fica no painel.
5. **Produtos:** o CEO lança um produto em *Produtos*. No relógio, abra **Conversar** e pergunte a Ted "tem <produto>?" para ouvir o SKU, preço e fonte. No painel, o CEO pode abrir **Conversar com Ted** e perguntar "como está a empresa?" para ouvir o resumo.
6. **Gravar:** no relógio, toque em **Gravar**, fale, pare, revise e envie. O CEO ouve em *Gravações*.
7. **Ver relógio (CEO):** abra a visualização do funcionário pela lista de funcionários ou pelo nome acima das tarefas.
8. **Base de conhecimento:** cadastre um PDF de até 10 MB e 150 páginas. Documentos digitalizados ficam disponíveis para download. A geração de treinamento usa PDFs com texto pesquisável.
9. **Relatórios:** use **Gerar Relatório** para salvar uma visão dos últimos 30 dias, com métricas gerais e por funcionário.

## Regras de segurança do MVP

- Empresa e perfil são validados no servidor em **toda** leitura e escrita. Um CEO não vê dados de outra empresa, e um funcionário só vê o que é dele.
- Só o CEO acessa o painel e cadastra funcionários, tarefas, testes e produtos. Só o funcionário aceita, recusa, conclui, responde e grava no relógio.
- A recusa exige motivo. Repetir a mesma ação não duplica nada (idempotência), e cada mudança gera evento na trilha.
- O gabarito do teste nunca vai para o relógio antes da resposta, e cada teste é respondido uma vez.
- Em **Gravar**, o funcionário inicia a gravação e revisa antes de enviar ao CEO. Áudios e PDFs ficam em `media/` e têm acesso controlado pela API.
- O agente não inventa preço, estoque nem aplicação: cita a fonte do produto e manda dúvidas técnicas para um humano.

## Arquitetura

Django 5.2 + SQLite + HTML/CSS/JS sem etapa de build.

- `core/models.py`: `Tenant`, `Membership` (CEO/funcionário), `Mission` (tarefa: enviada → aceita/recusada → concluída), `MissionEvent`, `Training` (teste), `Recording` (gravação), `CatalogItem` (produto), `VoiceLog`, `SecurityEvent`.
- `core/services.py`: rascunho de tarefa a partir da fala, consulta a produtos, intenções do agente, validação de testes e métricas. Funciona **sem internet**. Com `OPENAI_API_KEY`, o rascunho usa o provedor, com saída validada e confirmação humana.
- `core/ai.py` e `core/operations.py`: integração com o Gemini, validação do destinatário, seleção de contexto para os treinamentos, relatórios e extração de texto dos PDFs.
- `core/views.py`: páginas e API.
- `templates/watch.html` + `static/watch.js` + `static/watch.css`: o relógio.
- `core/ted.py` + `static/ted.js`: contexto por perfil, respostas demonstrativas e conversa por voz do Ted.
- `templates/panel.html` + `static/panel.js`: o painel do CEO.
- `static/live.js` e `static/pcm-worklet.js`: captura e transcrição de áudio em tempo real.

## Testes

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
```

Cobertura: login e roteamento (funcionário só no relógio), espelho do relógio para o CEO (somente leitura, sem cruzar empresas), isolamento entre empresas, permissões por perfil, CSRF (inclusive token velho), ciclo de tarefa com horários e eventos, recusa com motivo obrigatório, idempotência, testes (sem vazar gabarito, resposta única), gravação (revisão obrigatória, tipo de arquivo, acesso ao áudio), produtos lançados pelo CEO e consultados pelo agente, e escalonamento de pergunta técnica.

## Limites

Protótipo local com **dados fictícios**. As senhas de teste são fixas e o DEBUG mostra atalhos de login: **não publique em rede aberta**. Voz e gravação dependem do navegador, da permissão do microfone e de contexto seguro (localhost/HTTPS). Alguns navegadores processam o reconhecimento de voz em serviços externos. Antes de usar com pessoas reais: base legal, aviso e política de retenção das gravações, revisão jurídica e de privacidade e o aval do responsável.
