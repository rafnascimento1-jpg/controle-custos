# Resumo semanal somente leitura

Workflow agendado que lê o workspace no Firestore, agrega a semana anterior
(segunda a domingo) e publica **uma issue por semana** neste repositório
privado, com somente agregados: receitas, despesas, saldo, comparação com a
semana anterior, totais por categoria e por membro, obrigações dos próximos
7 dias e acertos pendentes. **Nenhuma descrição de lançamento individual**
entra na issue. Nomes de membros e categorias aparecem nos totais.

- Workflow: `.github/workflows/resumo-semanal.yml`
- Script: `scripts/resumo_semanal.py`
- Agregação (pura e testável): `src/weekly_summary.py`
- Horário: segunda-feira ~07:00 em America/Recife (`cron: "0 10 * * 1"`,
  pois o GitHub agenda em UTC). Execuções agendadas do GitHub podem atrasar
  em períodos de pico; o resumo continua sendo da semana anterior completa.
- Idempotência: rodar de novo na mesma semana atualiza a mesma issue
  (identificada por um marcador oculto no corpo), sem duplicar.
- Data efetiva: compras no crédito, parcelas e recorrências pesam pelo
  `mes_referencia` (primeiro dia daquele mês), como na fatura; os demais
  lançamentos pesam pela `data`.

## Modelo de segurança

- O Muse **não** recebe credencial do Firebase, chave de criptografia,
  código do workspace nem acesso de escrita aos dados. Ele só lê a issue
  de agregados neste repositório privado.
- Os segredos vivem apenas nos **GitHub Actions secrets** deste
  repositório e são usados dentro do runner efêmero do workflow.
- A conta de serviço do Firebase deve ser **dedicada e somente leitura**
  (abaixo). Mesmo assim, trate a chave dela como segredo: o IAM do
  Firestore é por projeto, então uma conta somente leitura consegue ler
  os documentos do projeto (a descriptografia continua exigindo a chave
  Fernet, que é outro secret separado).
- Permissões do workflow: `contents: read` e `issues: write`. Nada mais.
- Nunca cole valores de segredo em chat, issue, PR ou commit. Se algum
  vazar, revogue/rotacione na hora (seção "Como revogar").

## Configuração (feita pelo dono do projeto)

### 1. Criar a conta de serviço somente leitura no Google Cloud

1. Abra o [Google Cloud Console](https://console.cloud.google.com/) no
   mesmo projeto do Firebase do app.
2. **IAM e administrador → Contas de serviço → Criar conta de serviço**.
   Nome sugerido: `resumo-semanal-readonly`.
3. Conceda somente leitura ao Firestore. Opção simples:
   papel predefinido **Cloud Datastore Viewer**
   (`roles/datastore.viewer`). Opção mais enxuta: crie um papel
   personalizado em **IAM e administrador → Papéis** com apenas
   `datastore.entities.get` e `datastore.entities.list` e conceda esse
   papel à conta. Não conceda Editor, Owner nem papéis de escrita.
4. Na conta criada, **Chaves → Adicionar chave → Criar nova chave → JSON**
   e baixe o arquivo. Ele é um segredo: não commite, não envie por chat.
5. Converta o JSON para base64 em uma linha, localmente. Exemplos:
   - Linux: `base64 -w0 chave.json`
   - macOS: `base64 -i chave.json | tr -d '\n'`
   - Windows (PowerShell):
     `[Convert]::ToBase64String([IO.File]::ReadAllBytes("chave.json"))`
6. Depois de cadastrar o secret no GitHub (passo 3), apague o arquivo da
   chave da sua máquina ou guarde-o em um cofre de senhas.

### 2. Descobrir o ID do workspace

No [Firebase Console](https://console.firebase.google.com/), abra
**Firestore Database** e veja o ID do documento na coleção `workspaces`
(formato `ws_xxxxxxxx` quando é o workspace próprio). Alternativa: em
`usuarios/{seu_uid}`, o campo `workspace_id`. Não é preciso compartilhar
esse valor com ninguém; ele vai direto para o secret do GitHub.

### 3. Criar os secrets no GitHub

Neste repositório: **Settings → Secrets and variables → Actions → New
repository secret**. Crie exatamente estes três:

| Secret | Valor |
|---|---|
| `CONTROLE_CUSTOS_FIREBASE_SERVICE_ACCOUNT_B64` | JSON da conta de serviço somente leitura, em base64 (passo 1) |
| `CONTROLE_CUSTOS_CHAVE_CRIPTOGRAFIA` | A mesma chave Fernet já usada pelo app (secret `CHAVE_CRIPTOGRAFIA` do Streamlit) |
| `CONTROLE_CUSTOS_WORKSPACE_ID` | ID do documento em `workspaces/` (passo 2) |

### 4. Primeira execução manual (teste)

1. **Actions → Resumo semanal (somente leitura) → Run workflow**.
2. Deixe `semana_inicio` vazio para resumir a semana anterior, ou informe
   a segunda-feira desejada (`YYYY-MM-DD`).
3. Confira a issue criada/atualizada com o título
   `Resumo semanal — DD/MM/AAAA a DD/MM/AAAA` e valide os totais contra o
   app. Rodar de novo deve atualizar a mesma issue, sem duplicar.

Só depois desse primeiro sucesso faz sentido agendar qualquer leitura
automática da issue (por exemplo, pelo Muse nas segundas de manhã).

## Teste local sem dados reais

Com um JSON sintético no formato do dicionário do workspace:

```bash
python scripts/resumo_semanal.py --dados-json exemplo.json --dry-run
python -m unittest tests.test_weekly_summary -v
```

## Como revogar

- **Pausar:** Actions → Resumo semanal → `···` → *Disable workflow*.
- **Cortar o acesso aos dados:** apague os três secrets acima
  (Settings → Secrets and variables → Actions) e, no Google Cloud,
  desative/apague a conta de serviço `resumo-semanal-readonly` ou pelo
  menos a chave dela. Isso não afeta o app publicado, que usa outra
  credencial.
- **Cortar a leitura dos resumos:** remova o acesso do Muse a este
  repositório nas configurações do GitHub App instalado, e apague as
  issues de resumo se quiser.
- Se a chave Fernet vazar, rotacioná-la exige recifrar os dados do app;
  trate como incidente separado, não como parte desta integração.
