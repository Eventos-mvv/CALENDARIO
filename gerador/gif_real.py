import os
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web')
import asyncio, base64, io, sys, ast, http.server, threading, functools
import cairocffi as cairo
from PIL import Image
from playwright.async_api import async_playwright

RW, RH = 1120, 680          # 3D render size
OW = 540                    # output width
MAPH = 389; BAND = 0; H = MAPH + BAND

def hx(h): return tuple(int(h[i:i+2], 16) / 255 for i in (1, 3, 5))
PESSEGO = hx('#FBC092')

def lista(ns):
    ns = sorted(ns)
    if len(ns) > 2 and ns == list(range(ns[0], ns[-1] + 1)): return f'{ns[0]} a {ns[-1]}'
    return ', '.join(map(str, ns[:-1])) + ' e ' + str(ns[-1]) if len(ns) > 1 else str(ns[0])

def faixa(alvos):
    if len(alvos) == 1:
        a = alvos[0]; return [('Setor', a[0]), ('Fileira', str(a[3])), ('Cadeira', str(a[4]))]
    if len({(a[0], a[1]) for a in alvos}) == 1:
        a = alvos[0]; return [('Setor', a[0]), ('Fileira', str(a[3])), ('Cadeiras', lista([x[4] for x in alvos]))]
    if len({a[0] for a in alvos}) == 1:
        return [('Setor', alvos[0][0]), ('lugares', str(len(alvos)))]
    return [('lugares', str(len(alvos)))]

def compor(img3d, alvos, legenda, la):
    W = 640
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); g = cairo.Context(surf)
    # 3d image
    buf = io.BytesIO(); img3d.resize((W, round(W * RH / RW)), Image.LANCZOS).save(buf, 'PNG'); buf.seek(0)
    pic = cairo.ImageSurface.create_from_png(buf)
    top = (MAPH - pic.get_height()) / 2
    g.set_source_surface(pic, 0, top); g.paint()
    if legenda:
        g.select_font_face('Poppins', 0, 1); g.set_font_size(14); e = g.text_extents(legenda)
        g.set_source_rgba(1, 1, 1, .94 * la); g.rectangle(20, 18, e[4] + 28, 34); g.fill()
        g.set_source_rgba(*hx('#8D1602'), la); g.move_to(34, 40); g.show_text(legenda)
    return Image.frombuffer('RGBA', (W, H), bytes(surf.get_data()), 'raw', 'BGRA', 0, 1).convert('RGB')

def servir(pasta):
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=pasta)
    h.log_message = lambda *a: None
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), h)
    threading.Thread(target=s.serve_forever, daemon=True).start(); return s

async def gerar(alvos, path, fps=8, modo='bolinha'):
    srv = servir(WEB)
    rows = sorted({(a[0], a[3]) for a in alvos})
    leg2 = f'Setor {rows[0][0]}, fileira {rows[0][1]}' if len(rows) == 1 else (f'Setor {rows[0][0]}' if len({r[0] for r in rows}) == 1 else 'Seus lugares')
    alvos_js = [list(a[:3]) for a in alvos]
    legs = ['Auditório da IEVV Taguatinga', leg2, leg2, 'Sua vista do palco', 'Sua vista do palco']
    async with async_playwright() as p:
        b = await p.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        pg = await b.new_page(viewport={'width': RW, 'height': RH})
        pg.on('console', lambda m: print('console:', m.text) if m.type in ('error', 'warning') else None)
        pg.on('pageerror', lambda e: print('pageerror:', e))
        await pg.goto(f'http://127.0.0.1:{srv.server_port}/cena.html')
        await pg.wait_for_function('window.pronto === true', timeout=60000)
        durs = await pg.evaluate('a => preparar(a[0], a[1], a[2])', [alvos_js, modo, [f'{a[0]}-{a[4]}' if len(a) > 4 else '' for a in alvos]])
        frames = []; t = 0
        for si, d in enumerate(durs):
            n = round(d * fps)
            for i in range(n):
                u = i / n
                url = await pg.evaluate('([s,u,t]) => quadro(s,u,t)', [si, u, t])
                img = Image.open(io.BytesIO(base64.b64decode(url.split(',')[1]))).convert('RGB')
                same = si in (2, 4) or (si == 0)
                la = 1 if same else min(1, (i + 1) / 4)
                frames.append(compor(img, alvos, legs[si], la)); t += 1 / fps
        await b.close()
    srv.shutdown()
    first = frames[0]
    last = frames[-1]
    for i in range(1, 5): frames.append(Image.blend(last, first, i / 5))
    hh = round(H * OW / 640)
    frames = [f.resize((OW, hh), Image.LANCZOS) for f in frames]
    import tempfile, subprocess, os
    tmp = tempfile.mkdtemp()
    for k, f in enumerate(frames): f.save(f'{tmp}/f{k:04d}.png')
    dither = os.environ.get('DITHER', 'none')
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-framerate', str(fps), '-i', f'{tmp}/f%04d.png',
        '-filter_complex', f'[0:v]split[a][b];[a]palettegen=stats_mode=single:max_colors=256[p];[b][p]paletteuse=new=1:dither={dither}',
        '-loop', '0', path], check=True)
    subprocess.run(['rm', '-rf', tmp])
    subprocess.run(['gifsicle', '-O3', '--lossy=30', '-b', path], check=True, stderr=subprocess.DEVNULL)
    return frames

if __name__ == '__main__':
    alvos = ast.literal_eval(sys.argv[2]) if len(sys.argv) > 2 else [('B', 5, 8)]
    fr = asyncio.run(gerar(alvos, sys.argv[1], modo=sys.argv[3] if len(sys.argv) > 3 else 'bolinha'))
    n = len(fr)
    sheet = Image.new('RGB', (OW * 2, fr[0].height * 2))
    for j, i in enumerate([0, int(n * .3), int(n * .5), n - 10]): sheet.paste(fr[i], ((j % 2) * OW, (j // 2) * fr[0].height))
    sheet.save('sheet.png')
