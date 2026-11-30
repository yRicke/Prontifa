# Prontifa

MVP web local de gestão empresarial e smartwatch corporativo simulado.

## Início rápido (Windows / PowerShell)

Requisitos: Git e Python 3.11 ou superior (recomendado 3.12).

```powershell
git clone https://github.com/yRicke/Prontifa.git
cd Prontifa
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

No Linux/macOS: crie o ambiente com `python3 -m venv .venv`, use `source .venv/bin/activate`, `pip install -r requirements.txt`, `cp .env.example .env` e execute os comandos `python manage.py migrate` e `python manage.py runserver`.

- Painel: http://127.0.0.1:8000/
- Relógio: http://127.0.0.1:8000/watch/
- Outro relógio: http://127.0.0.1:8000/watch/?code=XYZ789

## Demonstração

1. Abra o relógio e observe o código AXB123.
2. No painel, vá a Funcionários e vincule Ronaldo ao código AXB123. O relógio atualiza automaticamente em até alguns segundos.
3. Crie uma demanda para Ronaldo, por exemplo Conferir estoque. No relógio, abra Demandas, inicie e conclua.
4. Cadastre um procedimento em Base de conhecimento, por exemplo a política de trocas. Consulte esse conteúdo pelo Chat do relógio.
5. Crie um treinamento com perguntas e alternativas corretas. Responda pelo relógio; a API calcula a nota e o painel atualiza os resultados.
6. Em Gravador, use somente exemplos fictícios e autorizados. Se o navegador oferecer reconhecimento de voz, inicie a transcrição explicitamente; caso contrário, digite uma nota. Revise, confirme e envie.
7. Consulte Relatórios e exporte os indicadores CSV. É possível excluir os registros revisados.

## Arquitetura

Django, Django REST Framework (validação), SQLite, HTML/CSS/JavaScript sem etapa de build. Polling de 2 segundos no relógio e 3 no painel. O banco é compartilhado entre ambas as interfaces.

- `prontifa/`: configuração Django.
- `core/`: modelos, migrações, API, assistente e testes.
- `templates/`: interfaces.
- `static/`: estilos e lógica do navegador.

### IA

O chat tem um fallback demonstrativo baseado em busca de palavras e não exige chave nem gera custo externo. Para habilitar o modelo real, configure `OPENAI_API_KEY` no .env local e opcionalmente `OPENAI_MODEL`. O backend envia somente a pergunta e o contexto corporativo do funcionário (cadastro, demandas, títulos dos treinamentos e base de conhecimento); não envia registros de voz. A integração com o provedor pode gerar custos. Caso falhe, a interface informa o modo demo. Não coloque chaves no GitHub.

### Privacidade e limites

Este é um protótipo local com **dados fictícios**, sem login de produção. O código de seis caracteres é identificador, não credencial. O painel tem acesso aos dados do protótipo. Não publique em uma rede aberta nem use com funcionários reais.

O reconhecimento de voz depende do navegador, permissão do microfone e contexto seguro (localhost/HTTPS). Alguns navegadores podem processar voz em serviços externos. O Prontifa não armazena o áudio bruto. O funcionário revisa e aprova a transcrição, e o backend aplica mascaramento básico de CPF e e-mail. Não há garantia de anonimização, classificação automática profissional/pessoal ou conformidade LGPD. Não há monitoramento em segundo plano, análise automática de desempenho ou recomendação de decisões trabalhistas.

Para uso real será necessário autenticação e autorização por papel, provisionamento seguro de dispositivos, isolamento de empresas, revisão jurídica e de privacidade, base legal adequada, retenção, auditoria, segurança e avaliação dos provedores de IA/voz.

### Rede local

Por padrão, execute somente em localhost. Para uma demonstração com dados fictícios em uma rede privada e confiável, configure DJANGO_ALLOWED_HOSTS no .env com o IP do computador e execute `python manage.py runserver 0.0.0.0:8000`. O acesso remoto via HTTP pode não permitir o microfone; prefira localhost para testar voz.

## Testes

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test
```

Cobertura: páginas, pareamento, duplicidade, isolamento de demandas, quizzes, cálculo de nota, revisão de texto, mascaramento básico, chat demo e CSRF.
