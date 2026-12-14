# Wrapper PWA — Controle de Custos

## Configuração

Abra `index.html` e substitua `STREAMLIT_APP_URL` no início do script pela URL pública do app Streamlit, mantendo `?embed=true` (por exemplo, `https://meu-app.streamlit.app/?embed=true`).

## Publicar no GitHub Pages

No GitHub, abra **Settings → Pages**, escolha **Deploy from a branch**, selecione a branch e a pasta `/ (root)` se publicar a raiz do repositório. Como este wrapper fica em `pwa-wrapper/`, publique-o como raiz do site — por exemplo, usando essa pasta como diretório de publicação em um workflow de Pages, ou copiando seu conteúdo para a raiz de uma branch de deploy. O site deve ser servido por HTTPS para que a instalação PWA funcione.

## Testar no Chrome para Android

Abra a URL publicada no Chrome para Android e use **Instalar app** no menu ou **Adicionar à tela inicial**. Abra o atalho instalado para confirmar que o wrapper inicia em modo standalone e carrega o app em tela cheia.

Teste também a autenticação Firebase dentro do iframe: faça login e logout, atualize a página e verifique se a sessão persiste. Cookies de terceiros ou políticas de autenticação podem se comportar de forma diferente em um iframe no Chrome mobile; se o login não funcionar, confirme as configurações de domínio e cookies do Firebase e teste o app Streamlit diretamente.

## Ícones

Os ícones `icons/icon-192.png` e `icons/icon-512.png` são gerados por `generate_icons.py` usando Pillow (`python generate_icons.py`). Para substituí-los, coloque PNGs quadrados de 192×192 e 512×512 nos mesmos caminhos e nomes; o manifesto e o ícone do iOS continuarão apontando para eles.
