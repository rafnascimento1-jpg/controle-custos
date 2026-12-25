# 💰 Controle de Custos

Um aplicativo web moderno e modular desenvolvido em **Streamlit** e integrado ao **Firebase Firestore** para o gerenciamento colaborativo e eficiente de despesas, receitas, orçamentos, contratos e acertos financeiros mensais.

---

## 🚀 Funcionalidades Principais

* **Autenticação e Segurança**: Sistema completo de login, registo de utilizadores e recuperação de senha integrado ao Firebase Auth.
* **Workspaces Colaborativos**: Partilha de bases de dados entre utilizadores através de códigos de workspace, permitindo o controlo financeiro conjunto (ex: casais ou equipas).
* **Gestão Operacional**:
  * Registo e listagem de novos lançamentos (despesas e receitas).
  * Controlo de rendas mensais por membro.
* **Planeamento Financeiro**:
  * Orçamentos personalizados por categoria.
  * Projeções financeiras a médio/longo prazo.
  * Acompanhamento de financiamentos, dívidas/empréstimos concedidos e renovação de contratos com alertas de antecedência.
* **Análise e Relatórios**:
  * Gestão de acertos de contas pendentes e históricos.
  * Relatórios detalhados do comportamento financeiro.
* **Configurações e Flexibilidade**:
  * Gestão de categorias personalizadas.
  * Importação de dados via Excel.
  * Seletor de mês de referência global interativo e opção de ocultar valores confidenciais (`👁️/🙈`).

## 🔐 Firestore e workspaces

O documento `workspaces/{workspace_id}` mantém os metadados e a configuração do
workspace. Lançamentos, recorrências, acertos, antecipações, dívidas,
financiamentos e contratos são gravados em chunks cifrados na subcoleção
`_snapshots`, para evitar que o documento principal cresça sem limite. A API
Python continua entregando essas informações às páginas no mesmo formato de
listas/dicionários usado anteriormente.

Workspaces no formato legado (um único documento com todos os dados) continuam
sendo lidos. A migração é feita no primeiro salvamento bem-sucedido: o novo
snapshot é gravado antes de o documento principal trocar seu ponteiro, portanto
uma falha deixa a versão anterior ativa. Não é necessário executar uma migração
manual.

O arquivo [`firestore.rules`](./firestore.rules) é uma base de regras para
leituras/escritas via SDK cliente. Publique e revise as regras em
**Firebase Console → Firestore Database → Regras**. Elas usam
`usuarios/{uid}.workspace_id` como vínculo de membro e bloqueiam escrita direta
em `usuarios`; alterações de vínculo devem passar pelo backend confiável. O
servidor usa Firebase Admin SDK, que ignora as regras do Firestore. Portanto,
publique também a configuração IAM mínima para a conta de serviço e mantenha a
validação de vínculo no backend: publicar as regras não substitui essas
proteções.

---

## 📅 Resumo semanal somente leitura

Um workflow agendado do GitHub Actions
(`.github/workflows/resumo-semanal.yml`) lê o workspace com uma conta de
serviço somente leitura, agrega a semana anterior e publica uma issue por
semana neste repositório privado, só com agregados (sem descrições de
lançamentos individuais). Configuração, modelo de segurança e revogação:
[`docs/resumo-semanal.md`](./docs/resumo-semanal.md).

---

## 🛠️ Tecnologias Utilizadas

* [Python 3.12](https://www.python.org/)
* [Streamlit](https://streamlit.io/) (Interface Web Interativa)
* [Firebase Firestore](https://firebase.google.com/) (Base de dados NoSQL em tempo real)
* `pandas` (Manipulação e análise de dados)

---

## 📂 Estrutura do Projeto

```text
controle-custos/
├── app.py                # Ponto de entrada principal da aplicação Streamlit
├── src/
│   ├── config.py         # Configurações visuais e estilos CSS
│   ├── finance_engine.py # Lógica de cálculo financeiro e membros
│   ├── firebase_service.py# Camada de integração com o Firebase Firestore
│   ├── utils.py          # Funções utilitárias (formatação de moeda, datas, etc.)
│   └── pages/            # Módulos de páginas da aplicação
│       ├── operacao.py   # Registo, listas e rendas
│       ├── planejamento.py# Orçamentos, projeções, financiamentos e contratos
│       ├── analise.py    # Acertos de contas e relatórios
│       └── configuracao.py# Categorias e importação de dados
└── README.md