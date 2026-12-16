"""Robô dos GIFs de assento: pergunta à Central quais GIFs faltam, gera e salva em email/assentos/."""
import os, sys, json, asyncio, urllib.request, urllib.parse
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import gif_real

PASTA = os.path.join(AQUI, '..', 'email', 'assentos')
MAPA = {'G': ([11]*6, -1), 'E': ([12]*5, -1), 'F': ([15]*5, 1), 'H': ([18]*6, 1),
        'A': ([10,10,12,12,12,12,10,9,9,12,11], -1), 'B': ([12,15,15,15,15,15,13,12,12,15,14], 1),
        'C': ([20,22,23,23,23,23,23,22,21,20,19], -1), 'D': ([11,12,13,13,17,19,19,19,18,17,16], 1)}

def conv(cod):
    s, n = cod.split('-'); num = n = int(n)
    ns, d = MAPA[s]
    for r in range(len(ns) - 1, -1, -1):
        if n <= ns[r]:
            return (s, r + 1, n if d > 0 else ns[r] - n + 1, len(ns) - r, num)
        n -= ns[r]
    raise ValueError(cod)

def main():
    url = os.environ['CENTRAL_URL'] + '?' + urllib.parse.urlencode({'acao': 'gifs', 'chave': os.environ['CENTRAL_CHAVE']})
    with urllib.request.urlopen(url, timeout=120) as r:
        j = json.loads(r.read().decode())
    if not j.get('ok'):
        sys.exit('Central recusou: ' + str(j))
    faltam = [g for g in j['gifs'] if g.startswith('cmco27-') and not os.path.exists(os.path.join(PASTA, g))]
    print(len(j['gifs']), 'GIFs na Central,', len(faltam), 'faltando')
    for nome in faltam[:25]:                     # no máximo 25 por rodada
        cods = nome[len('cmco27-'):-len('.gif')].split('_')
        try:
            alvos = [conv(c) for c in cods]
        except Exception as e:
            print('pulei', nome, e); continue
        asyncio.run(gif_real.gerar(alvos, os.path.join(PASTA, nome), modo='numerado'))
        print('gerado', nome, flush=True)

if __name__ == '__main__':
    main()
