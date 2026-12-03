# BellFM · vídeos diários

Motor que gera os Reels da série **"Cristo em cada capítulo"** da BellFM Podcast: vertical 1080×1920, 30 fps, texto animado em verde-limão e preto, logo BellFM, narração com a voz clonada "BellFM Voz" (ElevenLabs) e trilha sintetizada.

## Estrutura

- `engine/engine.py`: desenho dos quadros (fontes, cores, animações, fundo, logo).
- `engine/build.py`: lê um episódio em JSON, gera a narração, renderiza e monta o MP4 e a capa.
- `episodes/<id>.json`: roteiro de cada episódio (cenas, textos na tela, narração, legenda do post).
- `videos/<id>.mp4` e `videos/<id>_capa.jpg`: vídeos prontos, com link público para o Metricool.
- `assets/`: logo e banner.

## Gerar um episódio

```bash
pip install --break-system-packages numpy pillow
python3 engine/build.py episodes/mateus-02.json --out videos
```

Precisa de `ELEVENLABS_API_KEY` no ambiente (variável do ambiente "BellFM" no Claude Code). Nunca coloque a chave em arquivos deste repositório. `--no-voice` gera sem narração, para teste.

Se o ElevenLabs falhar (sem chave, conta bloqueada, rede), o motor usa automaticamente a voz sintética gratuita Kokoro (pm_alex, pt-BR) e informa `"voz": "voz gratuita"` no resultado. `BELLFM_VOICE=eleven` obriga a voz BellFM; `BELLFM_VOICE=kokoro` obriga a gratuita.

## Formato do episódio

Veja `episodes/mateus-01.json` como modelo. Cada cena tem:

- `label`: marca no topo (ex.: `MATEUS · 2:1-12`).
- `dur`: duração mínima em segundos; a cena estica sozinha para caber a narração.
- `narration`: o que a voz fala na cena (frases curtas, tom de pregação acolhedora).
- `elements`: textos na tela, cada um com `font` (`anton`, `mont`, `cardo`, `cardo_i`, `cardo_b`, `hebrew`, `greek`), `text`, `y`, `t0` (entrada), `t1` (saída, opcional), `size`, `color` (`cream`, `dim`, `lime`, `red`), `anim` (`rise` ou `pop`), `x` (opcional), `glow`, `weight`, `maxw`, `tracking`.
  - No texto, `{palavra}` fica verde-limão e `[palavra]` fica vermelha.
- `booms` (opcional): instantes de impacto sonoro.
- `fx` (opcional): `names_scroll`, `counter`, `arrow` ou `rules`.

Área segura: textos entre y=300 e y=1500; abaixo disso a interface do Instagram cobre.

## Regras editoriais

1. Cristocêntrico de verdade: todo capítulo mostra como aponta para Jesus, com detalhe específico do texto (palavra grega/hebraica, ligação com o Antigo Testamento, estrutura do capítulo). Nada genérico.
2. Gancho forte nos 2 primeiros segundos.
3. Citações bíblicas curtas; referência sempre na tela.
4. Afirmação debatida aparece como "muitos estudiosos notam", nunca como certeza.
5. Final com chamada: "Comente AMÉM" e "envie para quem precisa ouvir isso".
6. Série Mateus: entre 55 e 70 segundos (6 a 8 cenas). Salmo da manhã: 30 a 45 segundos.
7. Gancho de aplicação à vida: a primeira frase fala de algo que a pessoa vive hoje (ansiedade, notícias, família, cansaço, culpa) e o capítulo responde com Cristo. Ex.: "Você também está num deserto? Jesus venceu o seu." Ganchos só de estudo rendem menos.
8. Série visível: o `label` da primeira cena traz o episódio (ex.: `MATEUS 4 · EP 4/28`).
9. Chamada final para seguir: a última cena tem "SIGA A BELLFM" + "o capítulo de amanhã" (ou "o Salmo de amanhã"), além do AMÉM. Na narração: "Siga a BellFM para não perder o capítulo de amanhã."

Aprendizados (levantamento de 1 a 3/12/2026): Salmo 2 "O mundo em tumulto, Deus no trono" foi o melhor (457 no YouTube, 318 no Instagram); vídeos de 37 s renderam tanto quanto os de 90 s; ~1.200 visualizações no Instagram trouxeram só +2 seguidores, por isso a chamada para seguir é obrigatória.

## Série Salmo da manhã

- Arquivos `episodes/salmo-NNN.json` (três dígitos), com `"theme": "manha"` (fundo de amanhecer, menos partículas).
- 5 cenas, 30 a 45 segundos: gancho com "Bom dia", 2 cenas com o texto (1 ou 2 versículos curtos e um detalhe do hebraico), 1 cena "Cristo" (como o Salmo aponta para Jesus, com referência do Novo Testamento), 1 cena de oração curta terminando em "AMÉM" e na chamada para comentar.
- Use `episodes/salmo-001.json` como modelo.
