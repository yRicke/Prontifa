# Migração da interface dos simuladores

A interface do funcionário tem duas apresentações. Use **smartwatch** para a moldura do relógio ou **genérico** para o layout responsivo. Em ambas, **Tarefas** e **Aprender** são cartões desativados. **Conversar** abre o Ted por voz. **Gravar** transcreve a fala, permite revisar o texto e o envia ao módulo de gravações do sistema principal.

## Arquivos da interface

| Arquivos | Uso |
| --- | --- |
| `templates/simulator.html`, `templates/_watch_tiles.html`, `templates/_ted_chat.html` | Estrutura da interface, cartões e chat |
| `templates/base.html`, `templates/_logo.html` | Referência para o layout, a marca e o token CSRF |
| `static/app.css`, `static/watch.css`, `static/simulator.css` | Estilos usados nas duas apresentações |
| `static/common.js`, `static/ted.js`, `static/simulator.js` | Requisições, conversa com Ted, navegação e transcrição |
| `static/ted-ouvindo.png`, `static/ted-falando.png`, `static/ted-silenciado.png`, `static/ted-nao-ouviu.png` | Poses do mascote |

Adapte o layout base e a marca ao sistema principal. Use a autenticação, a autorização e o logout que ele já oferece. Neste repositório de teste, o painel e a vinculação por código só servem para abrir uma sessão de teste. A interface de destino usa sua própria sessão e mantém os cartões bloqueados.

Antes de carregar os scripts, configure `window.PRONTIFA.apiPrefix` com o prefixo da API no mesmo domínio, sem barra final, e `window.PRONTIFA.pairingUrl` com o destino a usar quando a sessão expirar. Se usar `common.js` como está, forneça a função global `csrfToken()` para requisições autenticadas por cookie. Sirva o simulador em HTTPS ou localhost para usar o microfone.

## APIs que a interface usa

Os caminhos abaixo são relativos a `apiPrefix`. Use a identidade autenticada em todas as operações.

| Operação | Contrato |
| --- | --- |
| `POST /api/ted/` | Recebe `{"transcript": "pergunta"}`. Responde com `{"reply": "resposta para falar", "log_id": 42}`. As funções bloqueadas ficam fora do contexto do Ted. |
| `POST /api/voice/<log_id>/feedback/` | Recebe `{"correct": true}`. O registro precisa pertencer ao usuário autenticado. |
| `GET /api/recordings/` | Valida a base de conhecimento e a seção de gravações para o usuário. Retorna `200` com `{"section_url": "/registros/transcricoes/"}` ou `503` com `{"error": "Motivo da indisponibilidade"}`. A interface usa a URL no link **Ver gravações**. |
| `POST /api/recordings/` | Recebe JSON com `{"transcript": "texto revisado", "duration_s": 12, "confirmed": true}`. Revalida as integrações antes de salvar. Retorna `201` com `{"id": "identificador"}`. Rejeite transcrições vazias ou acima de 8.000 caracteres, duração fora de 0 a 480 segundos e pedidos sem confirmação. |

**Gravar** usa o reconhecimento de fala do navegador. A requisição de gravação contém a transcrição revisada, a duração e a confirmação. O navegador pode usar o próprio serviço de reconhecimento. O armazenamento e a seção de gravações do sistema principal guardam e exibem o texto revisado. Rejeite envios de arquivos ou conteúdo de áudio.

## Integrações de Gravar

### Base de conhecimento

O desenvolvedor do sistema principal define e documenta a organização da base. Especifique a fonte dos dados, como o usuário se vincula à base, a granularidade (por empresa, equipe ou outra divisão) e as regras de acesso. A resolução deve acontecer no servidor, a partir da identidade autenticada. O resultado é um identificador estável da base autorizada que acompanha a transcrição salva. Uma pessoa sem base autorizada recebe o estado de indisponibilidade.

### Seção de gravações

O desenvolvedor informa o módulo responsável por salvar e disponibilizar as transcrições. O módulo deve ter uma seção navegável no mesmo domínio, autorizar cada acesso e persistir o texto revisado, o autor, a empresa, a referência à base de conhecimento e, se aplicável, a duração e a data. A tela de revisão do simulador chama o módulo ao tocar em **Salvar texto**. **Ver gravações** leva à seção do sistema principal.

### Configuração no repositório de teste

No Django deste repositório, configure os caminhos em `.env` para ligar as integrações. Por padrão, **Gravar** informa que elas ainda não foram configuradas.

```dotenv
SIMULATOR_KNOWLEDGE_PROVIDER=sistema.conhecimento.base_para_funcionario
SIMULATOR_RECORDINGS_MODULE=sistema.gravacoes.simulador
```

Os nomes acima são exemplos. O primeiro caminho aponta para uma função importável que recebe o `Membership` autenticado e retorna o ID da base como string ou `None`. O segundo aponta para um módulo com duas funções. Use o armazenamento e a tela do ambiente em que elas forem integradas.

| Função | Retorno esperado |
| --- | --- |
| `section_url(member)` | Caminho a partir da raiz, no mesmo domínio, ou `None` se não houver seção autorizada |
| `save_transcript(member, *, transcript, duration_s, knowledge_base)` | ID da transcrição que o módulo persistiu |

## Validação no ambiente de destino

1. Abra as apresentações em tela estreita e em desktop. Verifique que **Tarefas** e **Aprender** estão cinza e indisponíveis por toque e teclado.
2. Abra **Conversar** e confira a escuta, a resposta em português e as poses do Ted. Faça uma pergunta sobre um dado autorizado para o usuário.
3. Acesse **Gravar** com uma sessão cujas integrações estejam configuradas. Transcreva, revise e salve. Confira o texto e o vínculo com a base na seção indicada pelo módulo. Em seguida, use uma sessão sem base autorizada e confirme que a captura fica bloqueada.
4. Confira que as requisições de **Gravar** carregam texto em JSON e que o armazenamento de destino contém a transcrição.
