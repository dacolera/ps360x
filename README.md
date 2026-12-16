# ps360x

Emulador de Xbox 360 derivado do [Xenia Canary](https://github.com/xenia-canary/xenia-canary),
com um objetivo só: **evoluir a emulação até rodar como homebrew nativo no PS5.**

O caminho até lá passa por Linux. Todo o desenvolvimento, todos os testes e
toda a proteção contra regressões acontecem no Linux x86-64 com Vulkan, que é
o ambiente mais próximo do PS5 que dá para depurar com conforto: mesma
arquitetura de CPU (x86-64, Zen 2 no console), mesma API gráfica (Vulkan via
RADV) e as mesmas ferramentas de build (Clang, CMake, Ninja).

## Alvos

| Alvo | Papel | Situação |
| ---- | ----- | -------- |
| Linux x86-64 + Vulkan | desenvolvimento, CI e suíte canário | em uso |
| PS5 (homebrew nativo) | destino final | ainda não iniciado |

**Fora do escopo, e removidos do código:** Windows, Direct3D 12, DXBC,
XAudio2, XInput, OpenGL, macOS, Android e o JIT ARM64 (a64). Nada disso volta:
cada linha mantida precisa servir ao Linux ou ao PS5.

## Por que Linux primeiro

O port do PS5 segue o molde do port já feito para o
[Keisho/ModelX](https://github.com/dacolera/ModelX) (pasta `ps5/` daquele
repositório): SDK `ps5-payload`, Vulkan pelo RADV do projeto PS5_Vulkan (Mesa
com winsys do PS5, linkado de forma estática) e título empacotado como fake
SELF. Aquele port deixou claras as restrições do console, e elas guiam o
desenho daqui desde já:

- **W^X obrigatório.** Um título não mapeia memória anônima executável. O JIT
  usa memória compartilhada de JIT com duas visões (uma RW para escrever, uma
  RX para executar), e a visão RX precisa ficar a no máximo 2 GB do `.text`.
- **JIT só como root.** O processo precisa ser elevado por um helper residente
  (etaHEN, Lapy ou PS5SX2 Helper). O Xenia não tem interpretador de PowerPC,
  então sem o helper o ps360x não roda no console.
- **Páginas de 16 KB.** O Xenia protege páginas de 4 KB do guest para saber
  quando texturas e regiões vigiadas mudam. No PS5 essa granularidade precisa
  ser emulada. É o maior risco técnico do port.
- **Vulkan sem loader.** O driver vem linkado no executável; as funções são
  obtidas de `vk_icdGetInstanceProcAddr` e a imagem sai por `VK_KHR_display`,
  com extent fixo de 3840x2160. O RADV do PS5 tem uma única fila gráfica e não
  tem recursos esparsos.
- **Custos escondidos.** `CPUID` é interceptado pelo sistema e caro, ler o
  relógio é syscall, e `exit()` derruba o título como se fosse um crash.

Toda mudança de plataforma entra primeiro numa camada isolada e é exercitada
no Linux, de preferência num modo que simula essas restrições, antes de chegar
ao console.

## Proteção contra regressões

A metodologia vem do [Saton](https://github.com/dacolera/saton): nada entra
na `master` sem passar pelos níveis abaixo, e o resultado de cada jogo é
registrado em baselines versionadas. Jogos, BIOS, chaves, firmware e traces
**nunca** entram no repositório; só nomes e hashes.

| Nível | O que verifica | Onde roda | Situação |
| ----- | -------------- | --------- | -------- |
| N0 | suítes unitárias (`xenia-base-tests`, `xenia-cpu-tests`, `xenia-kernel-tests`) e os testes de instruções PPC | CI e antes de todo PR | no CI |
| N1 | o núcleo (cpu, kernel, gpu, vfs, apu, hid) só chama o sistema pela camada de plataforma (`xenia-base`, `xenia-ui`): `tools/check_core.py` lista os símbolos externos das bibliotecas do núcleo e recusa o que não está em `tools/check_core_allowlist.tsv`, onde ficam o runtime C e C++ e as dívidas conhecidas do port (memória do JIT, unwind, sinais de tempo real), que só podem diminuir. O build com as restrições do PS5 simuladas vem depois | CI | no CI |
| N2 | canário de GPU: traces de um quadro, capturados de jogos de motores diferentes, reproduzidos no lavapipe (Vulkan por software do Mesa), que dá sempre a mesma imagem; o SHA-256 de cada imagem é comparado com `tests/canary/gpu_baseline.tsv` (ver [docs/canary.md](docs/canary.md)) | CI | no CI |
| N3 | canário de jogos: cada jogo de `tests/canary/game_titles.tsv` sobe sem janela (Xvfb e lavapipe), sem entrada e com o relógio do console fixo, e termina como `ok`, `black`, `frozen`, `crash`, `hang` ou `slow`; o status é comparado com `tests/canary/game_baseline.tsv` (ver [docs/canary.md](docs/canary.md)). Controle por socket e entrada roteirizada vêm depois | local | em uso |
| N4 | biblioteca inteira, ao fechar um marco; quem cai de `ok` roda de novo para separar instabilidade de regressão | local | planejado |
| N5 | bench sem interface no próprio PS5, com log por TCP: mede se o console segura a velocidade antes de portar o resto | console | planejado |

Regras que valem para todos os níveis:

- Um jogo que estava `ok` e passou a qualquer outro estado é **REGRESSION** e
  bloqueia o merge.
- Imagens que mudaram sem mudar o resultado não bloqueiam, mas são olhadas
  uma a uma. Se melhoraram, a baseline é atualizada no próprio PR, em commit
  separado, com o motivo no corpo.
- Diferente do Saton, o Xenia é multithread e não reproduz a execução bit a
  bit. Por isso o N3 compara só o status de cada jogo (o hash perceptual da
  última imagem vai no relatório, para triagem), e o hash exato fica para o
  N2, onde o replay é determinístico.
- Saídas grandes (capturas, traces, relatórios) ficam fora do repositório e
  fora do disco do sistema.

## Como contribuir

- Toda mudança começa numa branch nova criada a partir de `origin/master`
  atualizada (`git fetch origin` antes). Nunca há commit direto na `master`.
- Nomes de branch com prefixo: `feat/`, `fix/`, `perf/`, `docs/`, `tools/`.
- Mensagens de commit em inglês, no imperativo e sem prefixo `[Tag]`, por
  exemplo `Drop the Direct3D 12 backend`. O corpo explica em prosa o que mudou
  no hardware emulado, a causa e o efeito no canário. O CI recusa assuntos com
  `[Tag]`.
- Travessão e meia-risca são proibidos em qualquer texto do projeto, commits
  incluídos. Use vírgula, dois-pontos ou parênteses.
- O merge é feito por pull request, depois de N0 verde no CI e da suíte
  canário sem REGRESSION.
- Antes de escrever código, leia o [guia de estilo](docs/style_guide.md) e
  rode o `clang-format`.

## Compilando

Só Linux x86-64, com Clang 20. O passo a passo completo, com as dependências,
está em [docs/building.md](docs/building.md).

```sh
git clone https://github.com/dacolera/ps360x.git
cd ps360x
./xb setup     # submódulos e dependências do sistema
./xb build     # build Debug; use --config=release para Release
./xb test      # nível N0
```

O executável fica em `build/bin/Linux/<Config>/xenia_canary`.

Para não instalar nada no sistema, rode qualquer comando dentro da imagem de
build, a mesma que o CI usa (só precisa de Docker):

```sh
tools/docker/run.sh ./xenia-build.py build
tools/docker/run.sh ./xenia-build.py test
```

O CI roda num runner próprio, dentro dessa mesma imagem, e só aceita código
de branches deste repositório: PRs vindos de forks nunca chegam à máquina do
runner.

## Roteiro

1. Remover tudo o que não é Linux x86-64 + Vulkan (em andamento).
2. Execução sem janela com socket de controle e determinismo (relógio fixo,
   entrada roteirizada); canário de GPU e de jogos com a primeira baseline.
3. Camada de plataforma explícita (memória, JIT, relógio, vídeo, áudio,
   entrada, arquivos) e o modo Linux que simula as restrições do PS5.
4. Toolchain do PS5 no molde do Keisho: primeiro o bench sem interface, depois
   vídeo, áudio e controle.

## Origem e licença

O ps360x é um fork do Xenia Canary, que por sua vez deriva do
[Xenia](https://github.com/xenia-project/xenia) de Ben Vanik e de todos os
seus colaboradores. Todo o crédito pela emulação de base é deles. O código
continua sob a licença BSD de 3 cláusulas (veja [LICENSE](LICENSE)).

## Aviso legal

Este projeto existe para pesquisar e documentar a emulação de hardware. Ele
não distribui jogos, BIOS, chaves nem firmware, e não serve para pirataria.
Use apenas cópias de jogos que você comprou e extraiu do seu próprio console.
