# AUTO. FICHA - OPE

Preenche as fichas do operador no portal. É um único arquivo `AutoFichaOPE.exe`:
não precisa de Python, de `.bat` nem de permissão de administrador. A máquina só
precisa ter o Google Chrome.

## Instalar em uma máquina

1. Baixe o `AutoFichaOPE.exe` na página **Releases** deste repositório.
2. Abra o arquivo. Ele se instala, cria os atalhos e abre o app.

O arquivo não tem assinatura digital, então o Windows pode mostrar "O Windows
protegeu o computador". Clique em **Mais informações** e **Executar assim mesmo**.

## Publicar uma atualização

1. Altere o código.
2. Aumente o número em `autoficha/__init__.py`, por exemplo de `5.0.0` para `5.0.1`.
3. Envie para a branch `main`.

O GitHub testa, gera o `.exe` e publica. Se algum teste falhar, nada é publicado.
Cada máquina procura versões novas ao abrir o app e a cada 30 minutos, baixa em
segundo plano e testa o arquivo antes de trocar. Uma execução em andamento nunca é
interrompida: a versão nova entra em uso quando o app é reaberto.

O repositório precisa ser **público**. Em um repositório privado, as máquinas não
conseguem baixar as atualizações.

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

Tudo em `%LOCALAPPDATA%\AutoFichaOPE`: o programa, o log (`autoficha.log`) e as
credenciais, criptografadas pelo Windows. Para desinstalar, feche o app e apague essa
pasta e os atalhos.

## Desenvolver

```
pip install -r requirements-dev.txt
python principal.py
python -m pytest
python tests/atualizacao_real.py
```
