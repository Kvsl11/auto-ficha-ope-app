# AUTO. FICHA - OPE

Preenche as fichas do operador no portal. É um único programa, sem Python, sem
`.bat` e sem permissão de administrador. O computador só precisa ter o Google Chrome.

## Baixar e instalar

Na página [Releases](../../releases/latest):

| Sistema | Arquivo |
| --- | --- |
| Windows 10 ou 11 | `AutoFichaOPE.exe` |
| Linux (64 bits) | `AutoFichaOPE-linux.tar.gz` |
| Mac com chip Apple | `AutoFichaOPE-mac-arm64.zip` |
| Mac com chip Intel | `AutoFichaOPE-mac-intel.zip` |
| Android 8 ou mais novo | `AutoFichaOPE-android.apk` |

Extraia, se vier compactado, e abra. Na primeira vez ele se instala sozinho. O programa
não tem assinatura digital, então o sistema pode pedir confirmação:

- **Windows:** Mais informações > Executar assim mesmo.
- **Mac:** tente abrir uma vez, depois Ajustes do Sistema > Privacidade e Segurança >
  Abrir Mesmo Assim.

Os arquivos sem extensão no release são usados pela atualização automática.

## Publicar uma atualização

1. Altere o código.
2. Aumente o número em `autoficha/__init__.py`, por exemplo de `5.0.0` para `5.0.1`.
3. Envie para a branch `main`.

O GitHub testa, gera os programas dos três sistemas e publica. Se algum teste falhar, nada é publicado.
Cada máquina procura versões novas ao abrir o app e a cada 30 minutos, baixa em
segundo plano e testa o arquivo antes de trocar. Uma execução em andamento nunca é
interrompida: a versão nova entra em uso quando o app é reaberto.

O repositório precisa ser **público**. Em um repositório privado, as máquinas não
conseguem baixar as atualizações.

## Segundo plano

Com "Trabalhar em segundo plano" ligado (o padrão), a janela do Chrome fica fora da área
visível e o app mostra a página ao vivo (`autoficha/visao.py` e `autoficha/palco.py`). Na
hora dos filtros a página se amplia e recebe o mouse e o teclado. "Ver o Chrome" traz a
janela de volta a qualquer momento.

## Android

O app fica em `android/` e usa o mesmo número de versão. Ele abre o portal dentro dele e
roda `android/app/src/main/assets/robo.js`, que segue os mesmos passos de
`autoficha/automacao.py`. Se o portal mudar, corrija os dois arquivos.

O APK publicado é o de `android/publicado`, já assinado. Ao mudar a versão, gere outro com
a mesma chave e troque o arquivo:

```
cd android
ANDROID_CHAVE=/caminho/chave.jks ./gradlew assembleRelease
cp app/build/outputs/apk/release/app-release.apk publicado/AutoFichaOPE-android.apk
```

Opcional: com a chave no secret `ANDROID_CHAVE_BASE64`, o GitHub faz isso sozinho. Nunca
coloque a chave no repositório.

## Bloquear o uso

Em `controle.json`, troque `"ativo"` para `false`. Os apps abertos são bloqueados em
alguns minutos e liberados quando o valor voltar para `true`. Nada é apagado das
máquinas.

## Migrar as máquinas que usam a versão antiga

Depois que o primeiro release deste repositório estiver publicado:

1. Copie `migracao/main.py` para o repositório antigo (`auto_fix_sgpa`), no lugar do
   `main.py` da raiz.
2. Aumente `"version"` no `config.json` de lá, com `"status": true`.

Na próxima vez que alguém abrir o app antigo, ele baixa e instala o novo, levando o
usuário e a senha salvos. O `credenciais.json` antigo, que guardava a senha em texto
puro, é apagado depois da importação. Se a migração falhar, a versão antiga abre
normalmente. Teste em uma máquina antes de publicar para todas.

## Onde ficam os arquivos

- Windows: `%LOCALAPPDATA%\AutoFichaOPE`
- Linux: `~/.local/share/AutoFichaOPE`
- Mac: `~/Library/Application Support/AutoFichaOPE`

Ali ficam o programa e o log (`autoficha.log`). A senha é criptografada pelo Windows ou
guardada no chaveiro do Mac e do Linux. Para desinstalar, feche o app e apague a pasta e
os atalhos.

## Site

A página de download fica em `docs/` e é publicada pelo GitHub Pages
(Settings > Pages > Deploy from a branch > `main` e `/docs`).

## Desenvolver

```
pip install -r requirements-dev.txt
python principal.py
python -m pytest
python tests/atualizacao_real.py
```
