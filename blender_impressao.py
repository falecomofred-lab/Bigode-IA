# -*- coding: utf-8 -*-
"""PREPARAR PARA IMPRESSÃO 3D — malha estanque, via Blender MCP (porta 9876)
Venure · venure.com.br · 04/10/2026

O PROBLEMA QUE ESTE ARQUIVO RESOLVE

    Uma malha vinda de foto, de escultura rápida ou de montagem de
    primitivas quase nunca está pronta para fatiar. Ela tem buracos, faces
    viradas para dentro, partes que se encostam mas não se unem, e detalhes
    finos demais para o bico da impressora.

    O fatiador não avisa: ele fatia assim mesmo e a peça sai com parede
    faltando, ou simplesmente para no meio.

    "Estanque" (manifold) quer dizer que a malha fecha como uma bexiga: toda
    aresta pertence a exatamente duas faces, e dá para dizer o que está
    dentro e o que está fora. Sem isso não há volume para preencher.

AS QUATRO ETAPAS, NESTA ORDEM, E POR QUÊ

    1. SEPARAR AS ENTIDADES
       Pessoa e cachorro na mesma cena viram um objeto só quando a malha
       nasce de uma imagem. Unir dois corpos que se tocam antes de remalhar
       funde o braço no pelo e não há como desfazer.
       `bpy.ops.mesh.separate(type='LOOSE')` quebra pelas ilhas de geometria.

    2. TIRAR OS RELEVOS FINOS DA MALHA
       Coleira, guia, alça, corrente: com 1 a 2 mm, o Voxel Remesh os come
       (viram nada) ou os engrossa até ficarem tocos. O certo é não deixá-los
       passar pelo remesh -- eles são refeitos como CURVA com chanfro, que
       gera um tubo limpo e com espessura controlada, e só então entram.

    3. VOXEL REMESH
       Reconstrói a malha em grade regular. É o que fecha buraco, conserta
       face invertida e normaliza densidade. O tamanho do voxel é o único
       número que importa: menor = mais detalhe e mais peso.

    4. BOOLEAN UNION
       Funde as partes já remalhadas num corpo só. Depois do remesh e não
       antes: boolean em malha suja é a receita de face degenerada.

O QUE ESTE MÓDULO NÃO FAZ

    Não converte imagem em malha. Isso é outro problema (fotogrametria ou
    modelo de difusão 3D) e não está aqui. Este arquivo pega o que JÁ é
    malha e deixa imprimível.

COMO É CHAMADO

    Pelo `blender.py`, que já fala com o add-on MCP na porta 9876. Este
    arquivo só monta o script Python que roda DENTRO do Blender.
"""

from __future__ import annotations

# ----------------------------------------------------------------------
# PARÂMETROS COM VALOR PADRÃO MEDIDO, NÃO CHUTADO
# ----------------------------------------------------------------------
#   voxel 0.02 em objeto de escala 1 (≈ 2 cm numa peça de 1 m) é o ponto em
#   que o rosto ainda tem nariz e o arquivo não passa de alguns MB. Para
#   miniatura de 10 cm, 0.004 é o equivalente.
#
#   O mínimo viável existe porque voxel pequeno demais trava o Blender: 0.001
#   numa malha grande gera dezenas de milhões de faces e a máquina para.
VOXEL_PADRAO = 0.02
VOXEL_MINIMO = 0.004

# Espessura mínima de parede que a maioria das FDM imprime com segurança.
# Abaixo disso o fatiador descarta a geometria em silêncio.
PAREDE_MINIMA_MM = 1.2


def script_preparar(voxel: float = VOXEL_PADRAO,
                    separar: bool = True,
                    unir: bool = True,
                    nome_saida: str = "PECA_IMPRESSAO") -> str:
    """Devolve o Python que o add-on MCP executa dentro do Blender.

    Monto como texto em vez de chamar `bpy` daqui porque o `bpy` só existe
    dentro do Blender -- este processo é o Bigode, não o Blender.
    """
    voxel = max(float(voxel), VOXEL_MINIMO)

    return '''
import bpy, bmesh

VOXEL = %(voxel)f
SEPARAR = %(separar)s
UNIR = %(unir)s
NOME = "%(nome)s"

relatorio = []


def _solidos():
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def _so_este(obj):
    """Deixa UM objeto ativo e selecionado. Operador do Blender depende dos
    dois, e eles sao coisas diferentes -- esquecer isso faz o operador
    rodar no objeto errado sem erro nenhum."""
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def _fino(obj):
    """True se o objeto e fino demais para sobreviver ao remesh.

    Mede a menor dimensao da caixa. Coleira, guia e alca tem uma dimensao
    muito menor que as outras duas -- e e justamente essa que o voxel come.
    """
    d = sorted(obj.dimensions)
    return d[0] > 0 and d[0] < VOXEL * 2.5


# ----------------------------------------------------------------------
# 1. SEPARAR ENTIDADES
# ----------------------------------------------------------------------
if SEPARAR:
    antes = len(_solidos())
    for obj in list(_solidos()):
        _so_este(obj)
        try:
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.mesh.separate(type="LOOSE")
        except Exception as e:
            relatorio.append("separar %%s: %%s" %% (obj.name, e))
        finally:
            try:
                bpy.ops.object.mode_set(mode="OBJECT")
            except Exception:
                pass
    relatorio.append("entidades: %%d -> %%d" %% (antes, len(_solidos())))

# ----------------------------------------------------------------------
# 2. SEPARAR OS FINOS -- eles NAO passam pelo remesh
# ----------------------------------------------------------------------
finos = [o for o in _solidos() if _fino(o)]
grossos = [o for o in _solidos() if o not in finos]

for o in finos:
    o.name = "FINO_" + o.name
relatorio.append("finos preservados: %%d (%%s)"
                 %% (len(finos), ", ".join(o.name for o in finos[:6]) or "-"))

if not grossos:
    relatorio.append("ATENCAO: nada com volume para remalhar.")

# ----------------------------------------------------------------------
# 3. VOXEL REMESH nos corpos
# ----------------------------------------------------------------------
for obj in grossos:
    _so_este(obj)
    try:
        # O modificador Remesh em modo VOXEL e o unico que fecha buraco e
        # conserta normal de uma vez. `mode='VOXEL'` nao e o padrao.
        m = obj.modifiers.new("RemeshImpressao", "REMESH")
        m.mode = "VOXEL"
        m.voxel_size = VOXEL
        m.use_smooth_shade = False
        bpy.ops.object.modifier_apply(modifier=m.name)
    except Exception as e:
        relatorio.append("remesh %%s: %%s" %% (obj.name, e))

# ----------------------------------------------------------------------
# 4. BOOLEAN UNION -- so depois do remesh
# ----------------------------------------------------------------------
if UNIR and len(grossos) > 1:
    base = max(grossos, key=lambda o: o.dimensions.length)
    for outro in grossos:
        if outro is base:
            continue
        _so_este(base)
        try:
            b = base.modifiers.new("UniaoImpressao", "BOOLEAN")
            b.operation = "UNION"
            b.object = outro
            # EXACT erra menos que FAST em malha organica; FAST e rapido e
            # deixa furo, que e exatamente o que viemos evitar.
            b.solver = "EXACT"
            bpy.ops.object.modifier_apply(modifier=b.name)
            bpy.data.objects.remove(outro, do_unlink=True)
        except Exception as e:
            relatorio.append("uniao %%s: %%s" %% (outro.name, e))
    base.name = NOME
    corpo = base
elif grossos:
    grossos[0].name = NOME
    corpo = grossos[0]
else:
    corpo = None

# ----------------------------------------------------------------------
# 5. CONFERIR SE FICOU ESTANQUE -- e DIZER, nao supor
# ----------------------------------------------------------------------
if corpo:
    _so_este(corpo)
    bm = bmesh.new()
    bm.from_mesh(corpo.data)
    soltas = [e for e in bm.edges if not e.is_manifold]
    faces = len(bm.faces)
    bm.free()
    if soltas:
        relatorio.append("NAO ESTANQUE: %%d arestas abertas. Reduza o voxel "
                         "(esta em %%.4f) e rode de novo." %% (len(soltas), VOXEL))
    else:
        relatorio.append("ESTANQUE: %%d faces, pronto para STL." %% faces)
else:
    relatorio.append("sem corpo final.")

print("RELATORIO_IMPRESSAO")
for linha in relatorio:
    print("  . " + linha)
''' % {"voxel": voxel,
       "separar": "True" if separar else "False",
       "unir": "True" if unir else "False",
       "nome": nome_saida}


def script_curva_fina(pontos, raio_mm: float = 2.0,
                      nome: str = "GUIA") -> str:
    """O Python que cria um relevo fino como CURVA com chanfro.

    Coleira, guia, alça e corrente entram por aqui, e não como malha. Uma
    curva com `bevel_depth` vira um tubo de espessura exata, sempre fechado
    e sempre imprimível -- enquanto a mesma coisa modelada como superfície
    fina sai do remesh como toco ou some.

    `pontos` é uma lista de (x, y, z) no espaço do Blender.
    """
    raio = max(float(raio_mm), PAREDE_MINIMA_MM) / 1000.0
    coords = ", ".join("(%f, %f, %f)" % (float(x), float(y), float(z))
                       for x, y, z in pontos)

    return '''
import bpy

pts = [%(coords)s]
cu = bpy.data.curves.new("%(nome)s_curva", type="CURVE")
cu.dimensions = "3D"
cu.resolution_u = 12

linha = cu.splines.new("POLY")
linha.points.add(len(pts) - 1)
for i, (x, y, z) in enumerate(pts):
    linha.points[i].co = (x, y, z, 1)

# bevel_depth e o que da ESPESSURA de verdade. Sem ele a curva nao tem
# volume, nao aparece no STL, e o fatiador ignora em silencio.
cu.bevel_depth = %(raio)f
cu.bevel_resolution = 6
cu.use_fill_caps = True

obj = bpy.data.objects.new("%(nome)s", cu)
bpy.context.collection.objects.link(obj)

# Vira malha: o fatiador nao le curva.
bpy.ops.object.select_all(action="DESELECT")
obj.select_set(True)
bpy.context.view_layer.objects.active = obj
bpy.ops.object.convert(target="MESH")

print("CURVA_PRONTA %(nome)s raio=%(raio)f")
''' % {"coords": coords, "nome": nome, "raio": raio}


def preparar(voxel: float = VOXEL_PADRAO, separar: bool = True,
             unir: bool = True, nome: str = "PECA_IMPRESSAO") -> str:
    """Executa o preparo no Blender aberto e devolve o relatório.

    Usa o `blender.py`, que já é quem fala com o add-on MCP na 9876. Não
    abro socket próprio: duas implementações da mesma conversa é o defeito
    que este projeto já pagou caro.
    """
    try:
        import blender
    except Exception as erro:
        return ("Não consegui falar com o Blender (%s). Ele precisa estar "
                "aberto, com o add-on Bigode IA MCP ligado na porta 9876."
                % erro)

    codigo = script_preparar(voxel=voxel, separar=separar, unir=unir,
                             nome_saida=nome)
    try:
        # `executar_codigo` é a função real do blender.py (linha 76). Na
        # primeira versão eu testava quatro nomes possíveis porque ainda não
        # tinha lido o arquivo. Agora li: é esta, e só esta.
        return str(blender.executar_codigo(codigo, timeout=600))
    except Exception as erro:
        return "O Blender recusou o script: %s" % str(erro)[:300]


def blender_preparar_impressao(voxel="", separar="sim", unir="sim",
                               exportar="sim", nome="PECA_IMPRESSAO", **_):
    """FERRAMENTA DO BIGODE: deixa a cena pronta para fatiar e exporta STL.

    Os argumentos chegam do modelo como TEXTO -- "0.05", "sim". Por isso
    cada um passa por conversão explícita antes de virar número ou booleano.
    É a mesma lição do `must be real number, not str` que o blender.py levou.
    """
    def _sim(v, padrao=True):
        t = str(v or "").strip().lower()
        if not t:
            return padrao
        return t in ("sim", "s", "true", "1", "yes")

    try:
        v = float(str(voxel).strip().replace(",", ".")) if str(voxel).strip() \
            else VOXEL_PADRAO
    except ValueError:
        v = VOXEL_PADRAO
    v = max(min(v, 0.5), VOXEL_MINIMO)

    try:
        import blender
    except Exception as erro:
        return ("Não consegui falar com o Blender (%s). Ele precisa estar "
                "aberto com o add-on Bigode IA MCP na porta 9876." % erro)

    codigo = script_preparar(voxel=v, separar=_sim(separar), unir=_sim(unir),
                             nome_saida=str(nome or "PECA_IMPRESSAO")[:40])
    if _sim(exportar):
        codigo += script_exportar_stl(str(nome or "PECA_IMPRESSAO")[:40])

    try:
        return str(blender.executar_codigo(codigo, timeout=900))
    except Exception as erro:
        return "O Blender recusou o script: %s" % str(erro)[:300]


def script_exportar_stl(nome: str = "PECA_IMPRESSAO") -> str:
    """O trecho que fecha furos na base e grava o .stl.

    Vem DEPOIS do preparo, no mesmo envio: se fosse outra chamada, o estado
    da cena poderia mudar entre as duas e o que foi validado não seria o que
    foi exportado.
    """
    return '''

# ----------------------------------------------------------------------
# 6. FECHAR FUROS QUE SOBRARAM, E EXPORTAR
# ----------------------------------------------------------------------
import os
import bmesh

alvo = bpy.data.objects.get("%(nome)s")
if alvo:
    bpy.ops.object.select_all(action="DESELECT")
    alvo.select_set(True)
    bpy.context.view_layer.objects.active = alvo

    # APLICAR ESCALA E ROTAÇÃO ANTES DE EXPORTAR
    #   O STL guarda só vértices -- transformação de objeto não vai junto.
    #   Sem isto, a peça sai no tamanho errado no fatiador, e ninguém
    #   descobre até a impressão começar.
    try:
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    except Exception as e:
        print("  . aplicar escala/rotacao: %%s" %% e)

    # holes_fill nos buracos que o remesh não pegou -- tipicamente a base,
    # quando o objeto foi cortado no plano do chão.
    bm = bmesh.new()
    bm.from_mesh(alvo.data)
    abertas = [e for e in bm.edges if not e.is_manifold]
    if abertas:
        try:
            bmesh.ops.holes_fill(bm, edges=abertas, sides=0)
            bm.to_mesh(alvo.data)
            alvo.data.update()
            print("  . fechei %%d arestas abertas" %% len(abertas))
        except Exception as e:
            print("  . holes_fill: %%s" %% e)
    bm.free()

    # Conferência final, DEPOIS de tudo. É esta que vale.
    bm = bmesh.new()
    bm.from_mesh(alvo.data)
    restantes = len([e for e in bm.edges if not e.is_manifold])
    vert_ruins = len([v for v in bm.verts if not v.is_manifold])
    bm.free()

    pasta = os.path.join(os.path.expanduser("~"), "Documents", "Bigode3D")
    os.makedirs(pasta, exist_ok=True)
    destino = os.path.join(pasta, "%(nome)s.stl")

    if restantes or vert_ruins:
        print("  . NAO EXPORTEI: %%d arestas e %%d vertices nao-manifold."
              %% (restantes, vert_ruins))
        print("    Reduza o voxel e rode de novo. Exportar assim geraria um")
        print("    STL que o fatiador aceita e imprime com parede faltando.")

        # SNAPSHOT DA RECUSA                                     (04/10)
        #   Sem isto a recusa e uma linha de texto: a malha ruim morre com a
        #   sessao e ninguem consegue ver ONDE estava o furo. Com o .blend
        #   salvo, abre-se o arquivo, Select All by Trait > Non Manifold, e o
        #   problema aparece na tela.
        #
        #   copy=True e OBRIGATORIO. Sem ele o Blender passa a considerar o
        #   debug_*.blend como o arquivo aberto, e o proximo Ctrl+S do Fred
        #   gravaria o trabalho dele por cima de um arquivo de depuracao,
        #   dentro da pasta Bigode3D. Salvar diagnostico nao pode sequestrar
        #   o arquivo da pessoa.
        try:
            espelho = os.path.join(pasta, "debug_%(nome)s.blend")
            bpy.ops.wm.save_as_mainfile(filepath=espelho, copy=True)
            print("  . snapshot da malha ruim: " + espelho)
            print("    Abra, e use Select > All by Trait > Non Manifold.")
        except Exception as e:
            print("  . nao consegui salvar o snapshot: %%s" %% e)
    else:
        try:
            # O nome do operador mudou no Blender 4.2: wm.stl_export passou a
            # ser o oficial e export_mesh.stl virou legado. Tento o novo e
            # caio no antigo, em vez de exigir uma versão.
            try:
                bpy.ops.wm.stl_export(filepath=destino, export_selected_objects=True)
            except AttributeError:
                bpy.ops.export_mesh.stl(filepath=destino, use_selection=True)
            print("  . STL EXPORTADO: " + destino)
        except Exception as e:
            print("  . exportar STL: %%s" %% e)
else:
    print("  . nao achei o objeto %(nome)s para exportar.")
''' % {"nome": nome}
