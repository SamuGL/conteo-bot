import discord
from discord.ext import commands
import sqlite3
import re
import os
import asyncio
from datetime import datetime, timedelta, time

# --- CONFIGURACIÓN ---
TOKEN = os.getenv("TOKEN")
ID_CANAL_LOGS = 1323502547440500756  
# ---------------------

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents)

def init_db():
    conn = sqlite3.connect('almacen_datos.db')
    c = conn.cursor()
    c.execute("DROP TABLE IF EXISTS movimientos")
    c.execute('''CREATE TABLE movimientos 
                 (usuario TEXT, cantidad INTEGER, item TEXT, tipo TEXT, fecha TEXT)''')
    conn.commit()
    conn.close()

def limpiar(t):
    return t.replace('**', '').replace('`', '').strip()

def procesar_log(msg):
    patron = r"(metido|sacado)\s+x([\d.]+)\s+(.*?)\s+(?:al|del)\s+almacén"
    match = re.search(patron, msg.content)
    
    if match:
        item = limpiar(match.group(3))
        palabras_armas = ['Pistola', 'Revolver', 'WEAPON_']
        if any(arma.lower() in item.lower() for arma in palabras_armas):
            try:
                usuario_raw = msg.content.split('(')[0].replace('twicth', '')
                usuario = limpiar(usuario_raw)
                tipo = match.group(1)
                cantidad = int(match.group(2).replace('.', ''))
                fecha = msg.created_at.strftime("%d/%m/%Y %H:%M")
                return (usuario, cantidad, item, tipo, fecha)
            except:
                return None
    return None

@bot.event
async def on_ready():
    print(f'✅ Bot conectado como: {bot.user}')
    print("Listo para usar. Ejemplo: !pistolas 2")

@bot.command()
async def pistolas(ctx, dias: int = 2):
    """Escanea desde hace X días a las 00:00 hasta ahora"""
    
    # 1. Calcular rango de fechas
    ahora = datetime.now()
    fecha_inicio = ahora - timedelta(days=dias)
    # Ajustar a las 00:00:00 del día inicial
    fecha_inicio_completa = datetime.combine(fecha_inicio.date(), time.min)
    
    await ctx.send(f"⏳ Escaneando logs desde el **{fecha_inicio_completa.strftime('%d/%m/%Y a las %H:%M')}** hasta ahora...")

    # 2. Reiniciar base de datos para este reporte específico
    init_db()
    canal = bot.get_channel(ID_CANAL_LOGS)
    
    if not canal:
        await ctx.send("❌ No se encontró el canal de logs.")
        return

    conn = sqlite3.connect('almacen_datos.db')
    c = conn.cursor()
    contador = 0

    # 3. Escaneo en tiempo real
    async for message in canal.history(limit=None, after=fecha_inicio_completa):
        if message.author.id == bot.user.id: continue
        
        datos = procesar_log(message)
        if datos:
            c.execute("INSERT INTO movimientos VALUES (?, ?, ?, ?, ?)", datos)
            contador += 1
            if contador % 100 == 0:
                conn.commit()
                # Breve pausa para no ser bloqueado por Discord
                await asyncio.sleep(0.2)

    conn.commit()

    # 4. Obtener datos para el HTML
    c.execute("""
        SELECT usuario, item,
        SUM(CASE WHEN tipo = 'metido' THEN cantidad ELSE 0 END) as metido,
        SUM(CASE WHEN tipo = 'sacado' THEN cantidad ELSE 0 END) as sacado
        FROM movimientos 
        GROUP BY usuario, item
    """)
    filas = c.fetchall()
    conn.close()

    if not filas:
        await ctx.send(f"❌ No se encontraron pistolas en el periodo: {fecha_inicio_completa.strftime('%d/%m/%Y')} - {ahora.strftime('%d/%m/%Y')}")
        return

    # 5. Crear HTML detallado
    archivo_nombre = f"balance_armas_{ahora.strftime('%H%M%S')}.html"
    rango_texto = f"Desde {fecha_inicio_completa.strftime('%d/%m/%Y %H:%M')} hasta {ahora.strftime('%d/%m/%Y %H:%M')}"
    
    with open(archivo_nombre, "w", encoding="utf-8") as f:
        f.write(f"""<html><head><meta charset='UTF-8'><style>
            body{{font-family:sans-serif;background:#23272a;color:white;padding:20px;}}
            table{{width:100%;border-collapse:collapse;margin-top:10px;background:#2f3136;}}
            th,td{{padding:10px;border:1px solid #4f545c;text-align:center;}}
            th{{background:#5865f2;}}
            .pos{{color:#43b581;}} .neg{{color:#f04747;}}
            .header-info{{background:#202225; padding:15px; border-radius:8px; margin-bottom:20px; border-left: 5px solid #5865f2;}}
        </style></head><body>""")
        
        f.write(f"<div class='header-info'><h1>📊 Reporte de Armas</h1><p>🗓️ <b>Periodo:</b> {rango_texto}</p><p>🔎 <b>Registros encontrados:</b> {contador}</p></div>")
        
        usuarios = sorted(list(set([f[0] for f in filas])))
        for user in usuarios:
            f.write(f"<h2>👤 Usuario: {user}</h2>")
            f.write("<table><tr><th>📦 Arma</th><th>📥 Metido</th><th>📤 Sacado</th><th>⚖️ Balance</th></tr>")
            for f_user, f_item, f_met, f_sac in filas:
                if f_user == user:
                    bal = f_met - f_sac
                    clase = "pos" if bal >= 0 else "neg"
                    f.write(f"<tr><td>{f_item}</td><td>+{f_met}</td><td>-{f_sac}</td><td class='{clase}'><b>{bal}</b></td></tr>")
            f.write("</table>")
        f.write("</body></html>")

    # 6. Envío y limpieza
    try:
        await ctx.author.send(content=f"✅ Reporte generado con éxito.\n📅 **Rango:** {rango_texto}", file=discord.File(archivo_nombre))
        await ctx.send(f"📬 {ctx.author.mention}, te he enviado el reporte por mensaje privado.")
    except discord.Forbidden:
        await ctx.send(f"❌ {ctx.author.mention}, no pude enviarte el MD. ¡Abre tus mensajes privados!")
    
    os.remove(archivo_nombre)

bot.run(TOKEN)