# 💰 Controle de Custos

Aplicativo web modular desenvolvido com **Streamlit** e integrado ao **Firebase Firestore** para o gerenciamento colaborativo de despesas, receitas, orçamentos, contratos e acertos financeiros mensais.

---

## 🚀 Funcionalidades Principais

* **Autenticação e segurança**: login, cadastro de usuários e recuperação de senha integrados ao Firebase Authentication.
* **Workspaces colaborativos**: compartilhamento de dados entre usuários por meio de códigos de workspace, permitindo o controle financeiro conjunto, por exemplo, entre casais ou equipes.
* **Operação**:
  * Novo Lançamento e Lançamentos para registrar e consultar despesas e receitas.
  * Faturas de Cartão.
  * Assinaturas & Recorrências, com sincronização automática de lançamentos recorrentes via `src/recurrence_service.py`.
  * Renda Mensal por membro.
* **Planejamento**:
  * Orçamentos e Projeção financeira.
  * Financiamentos e Empréstimos Concedidos.
  * Contratos com alertas de vencimento.
* **Análise**:
  * Acerto de Contas e Histórico de Acertos.
  * Relatórios do comportamento financeiro.
* **Configuração**:
  * Categorias e Preset de Lançamentos.
  * Importar Excel.
  * Backup com exportação mensal para Excel, backup completo em JSON e resumo semanal anonimizado em JSON.
* **Preferências gerais**: seletor global do mês de referência e opção para ocultar valores confidenciais (`👁️/🙈`).

## 🔐 Firestore e workspaces

O documento `workspaces/{workspace_id}` mantém os metadados e a configuração do
workspace. Lançamentos, recorrências, acertos, antecipações, dívidas,
financiamentos e contratos são gravados em chunks criptografados na subcoleção
`_snapshots`, para evitar que o documento principal cresça sem limite. A API
Python continua entregando essas informações às páginas no mesmo formato de
listas/dicionários usado anteriormente.

Workspaces no formato legado (um único documento com todos os dados) continuam
sendo lidos. A migração é feita no primeiro salvamento bem-sucedido: o novo
snapshot é gravado antes de o documento principal trocar seu ponteiro, portanto
uma falha deixa a versão anterior ativa. Não é necessário executar uma migração
manual.

Cada salvamento bem-sucedido incrementa `_version` e registra `updated_at` e
`updated_by_uid` no documento principal. Se outra sessão avançar a revisão, a
gravação é bloqueada; a aplicação preserva os dados editados como pendentes,
oferece exportação local e retry, além de uma ação explícita para sobrescrever a
versão remota. A edição normal fica pausada enquanto houver uma gravação
pendente, evitando que uma nova alteração esconda a anterior. Snapshots antigos
só são removidos depois da troca confirmada do manifesto. A aba Backup exibe
estimativas de chunks/tamanho e contadores de leitura e escrita da sessão.

O arquivo [`firestore.rules`](./firestore.rules) é uma base de regras para
leituras/escritas via SDK cliente. Publique e revise as regras em
**Firebase Console → Firestore Database → Regras**. Elas usam
`usuarios/{uid}.workspace_id` como vínculo de membro e bloqueiam escrita direta
em `usuarios`; alterações de vínculo devem passar pelo backend confiável. O
servidor usa Firebase Admin SDK, que ignora as regras do Firestore. Portanto,
publique também a configuração IAM mínima para a conta de serviço e mantenha a
validação de vínculo no backend: publicar as regras não substitui essas
proteções.

## 🛠️ Tecnologias Utilizadas

* [Python 3.12](https://www.python.org/)
* [Streamlit](https://streamlit.io/) (interface web interativa)
* [Firebase Firestore](https://firebase.google.com/) (banco de dados NoSQL em tempo real)
* `pandas` (manipulação e análise de dados)

## ▶️ Execução local e PWA

Na raiz do repositório, inicie o aplicativo com:

```bash
streamlit run app.py
```

O wrapper PWA está em [`pwa-wrapper/`](./pwa-wrapper/).

## 📂 Estrutura do Projeto

```text
controle-custos/
├── app.py
├── firestore.rules
├── README.md
├── requirements.txt
├── pwa-wrapper/
│   ├── index.html
│   ├── manifest.json
│   ├── icons/
│   └── generate_icons.py
├── src/
│   ├── app_helpers.py
│   ├── backup_service.py
│   ├── config.py
│   ├── finance_engine.py
│   ├── firebase_service.py
│   ├── google_drive_service.py
│   ├── monthly_export.py
│   ├── recurrence_service.py
│   ├── ui_layout.py
│   ├── utils.py
│   ├── weekly_summary.py
│   └── pages/
│       ├── analise.py
│       ├── backup.py
│       ├── configuracao.py
│       ├── exportar.py
│       ├── faturas_cartao.py
│       ├── operacao.py
│       ├── planejamento.py
│       └── recorrencias.py
└── tests/
    ├── test_app_helpers.py
    ├── test_backup_service.py
    ├── test_firebase_service.py
    ├── test_monthly_export.py
    ├── test_recurrence_service.py
    ├── test_utils.py
    └── test_weekly_summary.py
```
