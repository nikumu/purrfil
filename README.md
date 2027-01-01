# Purrfil

**A gata que passeia pelos seus verdinhos.** Uma gata passeando pelo seu
gráfico de contribuições do GitHub, no README do seu perfil. Ela
atravessa o ano inteiro, semana por semana: dorme no maior trecho sem commits, fica de olho no ratinho que mora no seu melhor
dia e muda de humor conforme a sua sequência. Quem visita o perfil pode
alimentar a gata com um peixe, e ela agradece.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="dist/purrfil-escuro.svg">
  <source media="(prefers-color-scheme: light)" srcset="dist/purrfil-claro.svg">
  <img alt="Uma gata laranja passeando por um gráfico de contribuições do GitHub"
       src="dist/purrfil-claro.svg">
</picture>

<sub>O desenho acima usa dados fictícios de demonstração. No seu perfil, a
grade é a das suas contribuições de verdade, atualizada todo dia.</sub>

## O que ela faz

- **Passeia pela grade inteira** em uma volta de 40 segundos, e cada
  quadradinho dá uma piscada quando ela passa por cima.
- **Dorme no maior trecho vazio** do ano, com um "z" flutuando.
- **Caça o ratinho** que mora no dia com mais contribuições.
- **Muda de humor**: de barriga cheia depois de um peixe, animada em
  sequência longa, sonolenta quando você some e dormindo no teclado
  quando você some por muito tempo.
- **Come peixes dos visitantes**: quem abre uma issue com 🐟 alimenta a
  gata. O desenho mostra o total de peixes e quem mais alimentou.
  Vale um peixe por pessoa por hora, para ela não passar mal.
- **Tema claro e escuro**, seguindo o tema de quem está vendo o perfil.
- **Acessível**: o SVG carrega título e descrição para leitores de tela,
  cada quadradinho tem a data e o número de contribuições, e a animação
  respeita quem prefere movimento reduzido.

Tudo em Python puro, sem nenhuma dependência. O desenho é um SVG animado
gerado por uma GitHub Action; o README só mostra a imagem.

## Colocar no seu perfil

O repositório do perfil é aquele com o mesmo nome do seu usuário
(`SEU_USUARIO/SEU_USUARIO`). Se ainda não tiver um, crie um repositório
público com esse nome e um `README.md` dentro.

1. Copie o conteúdo da pasta [`modelo-perfil/`](modelo-perfil) para o
   repositório do seu perfil: o `purrfil.py`, a pasta `.github/`, a pasta
   `data/` e o trecho do README.
2. Cole o conteúdo de `modelo-perfil/TRECHO-DO-README.md` no seu
   `README.md`, trocando `SEU_USUARIO` pelo seu nome de usuário.
3. Se quiser, troque o nome e a cor da gata no começo de
   `.github/workflows/purrfil.yml` (`NOME_DA_GATA` e `COR_DA_GATA`).
4. Na aba **Actions** do repositório, abra "Purrfil" e
   aperte **Run workflow** para gerar o primeiro desenho. Depois disso
   ela se atualiza sozinha todo dia e a cada peixe recebido.

Se a Action reclamar de permissão ao publicar, confira em
**Settings → Actions → General → Workflow permissions** se está marcado
"Read and write permissions". Para os visitantes poderem alimentar a gata,
as issues do repositório do perfil precisam estar ativadas
(**Settings → General → Features → Issues**).

## Usar como Action em outro repositório

Depois de publicar este projeto, outros repositórios podem gerar a gata
sem copiar arquivo nenhum:

```yaml
- uses: SEU_USUARIO/purrfil@v1
  with:
    usuario: ${{ github.repository_owner }}
    nome-gata: Gata
    cor-gata: "#f59e0b"
    pasta-saida: dist
    estado: data/estado.json # opcional: onde ficam os peixes
```

A Action gera `dist/purrfil-claro.svg` e `dist/purrfil-escuro.svg`. Publicar os
arquivos de volta no repositório fica por conta do seu workflow; o
[`modelo-perfil/.github/workflows/purrfil.yml`](modelo-perfil/.github/workflows/purrfil.yml)
mostra um jeito completo de fazer isso, incluindo os peixes via issue.

## Rodar na sua máquina

Sem token, com um ano fictício, para ver como fica:

```bash
python3 purrfil.py gerar --demo --usuario exemplo
```

Com as suas contribuições de verdade:

```bash
GITHUB_TOKEN=seu_token python3 purrfil.py gerar --usuario SEU_USUARIO
```

Os desenhos saem em `dist/purrfil-claro.svg` e `dist/purrfil-escuro.svg`. Nunca
coloque o token dentro de um arquivo do repositório; na Action ele já vem
pronto como `GITHUB_TOKEN`.

Outras opções: `--nome-gata`, `--cor-gata #rrggbb`, `--duracao` (segundos
da volta), `--tema claro|escuro|ambos`, `--estado` (arquivo dos peixes) e
`--arquivo` (ler os dias de um JSON em vez da API). Veja tudo com
`python3 purrfil.py gerar --help`.

## Como funciona

1. A Action roda todo dia, no botão manual ou quando uma issue de peixe
   é aberta.
2. O `purrfil.py` lê o calendário de contribuições pela API GraphQL do
   GitHub, calcula total, dias ativos e sequências, e desenha os SVGs.
3. Se foi um peixe, o visitante entra no `data/estado.json`, a issue
   recebe um obrigado e é fechada sozinha.
4. Os SVGs novos são publicados no próprio repositório, e o README do
   perfil mostra a versão clara ou escura conforme o tema do visitante.

## Limites honestos

- A grade mostra o que a API do GitHub entrega para o token. Contribuições
  em repositórios privados dependem das configurações do seu perfil e do
  token; sem isso, contam só as públicas.
- Em repositório público parado por 60 dias, o GitHub desliga os
  agendamentos. Se a gata parar de atualizar, reative o workflow na aba
  Actions.
- A atualização diária gera um commit por dia no repositório do perfil.
  É o preço de manter o desenho em dia sem servidor nenhum.
- A animação usa SMIL, que os navegadores atuais tocam dentro de imagem.
  Em leitores que não tocam, a gata aparece parada no começo da grade,
  com todos os números legíveis.

## Desenvolvimento

```bash
python3 -m unittest discover -s tests -v
```

A suíte cobre os dados de demonstração, a leitura da API, as sequências,
a rota da gata, o desenho nos dois temas e as regras dos peixes.

## Inspiração e projetos parentes

Gato morando no perfil do GitHub não é ideia nova, e este projeto não
finge que é. O que ele faz é juntar peças que já existiam separadas: a
gata atravessando cada quadradinho do ano, o ratinho no melhor dia, a
cama no maior trecho vazio e o peixe de visitante com ranking, em
português e Python puro.

- [Platane/snk](https://github.com/Platane/snk): a cobrinha que come o
  gráfico de contribuições, inspiração assumida da rota pela grade.
- [YourTomo](https://github.com/knowprasad/YourTomo): um gato que vive
  no perfil e reage à sua atividade real, em SVG animado gerado por
  GitHub Action, com gráfico e cidade isométrica como desenhos separados.
- [Pet the Cat](https://dev.to/eevajonnapanula/pet-the-cat-1pgg), da
  Eevis (2020): visitante fazia carinho na gata do perfil abrindo uma
  issue, e um workflow atualizava o README.
- [readme-store](https://github.com/SAPTARSHI-coder/readme-store): o
  Blip, um fantasminha que come commits e é alimentado por visitantes
  via issue.
- [Create a GitHub Profile Pet with GraphQL](https://www.codedex.io/projects/create-a-github-profile-pet-with-graphql),
  do Codédex: um gatinho de README que dorme quando a sequência zera.

Nenhum código ou desenho desses projetos foi copiado; a gata, o ratinho
e os peixes daqui foram desenhados do zero.

## Licença

MIT. Veja [LICENSE](LICENSE).

---

*In English: an animated cat that walks across your GitHub contribution
graph in your profile README, sleeps on your longest empty stretch, hunts
a mouse on your best day, and can be fed fish by visitors through issues.
Pure Python, no dependencies, light and dark SVG generated by a GitHub
Action.*
