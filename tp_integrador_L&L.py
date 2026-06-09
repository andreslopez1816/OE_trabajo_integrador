from telegram import Update
from telegram import ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import Application, CommandHandler, ContextTypes
from telegram.ext import ConversationHandler
from telegram.ext import MessageHandler
from telegram.ext import filters
from telegram_bot_calendar import DetailedTelegramCalendar
from telegram.ext import CallbackQueryHandler
from datetime import date, datetime, timedelta

import csv
import os

#=============================================================================================
#VARIABLES DECLARADAS
#=============================================================================================

MENU = 0
ESPERANDO_DNI = 1
CALENDARIO = 2
ESPERANDO_DIAS = 3

TOKEN = "8897658500:AAFukGabD8Vg35lvIxTC5LmXudKD2C2qmMc"

#=============================================================================================
# FUNCIONES DEF
#=============================================================================================

def sumar_dias_habiles(fecha_inicio, dias):

    fecha = fecha_inicio

    dias_agregados = 1

    while dias_agregados < dias:

        fecha += timedelta(days=1)

        if fecha.weekday() < 5:
            dias_agregados += 1

    return fecha

#---------------------------------------------------------------------------------------------
def buscar_empleado(identificador):

    with open(
        "base_de_datos_empleados.csv",
        newline="",
        encoding="utf-8"
        ) as archivo:

        lector = csv.DictReader(archivo)

        for empleado in lector:
            print("BUSCANDO:", identificador)
            print("REGISTRO:", empleado)

            if (empleado["dni"] == identificador or empleado["legajo"] == identificador):

                return empleado

    return None

#---------------------------------------------------------------------------------------------
def actualizar_saldo(identificador, nuevo_saldo):

    empleados = []

    with open(
        "base_de_datos_empleados.csv",
        newline="",
        encoding="utf-8"
    ) as archivo:

        lector = csv.DictReader(archivo)

        for empleado in lector:

            if (
                empleado["dni"] == identificador
                or
                empleado["legajo"] == identificador
            ):

                empleado["dias_disponibles"] = str(
                    nuevo_saldo
                )

            empleados.append(empleado)

    with open(
        "base_de_datos_empleados.csv",
        "w",
        newline="",
        encoding="utf-8"
    ) as archivo:

        campos = [
            "legajo",
            "dni",
            "nombre",
            "area",
            "dias_disponibles"
        ]

        escritor = csv.DictWriter(
            archivo,
            fieldnames=campos
        )

        escritor.writeheader()
        escritor.writerows(empleados)

#---------------------------------------------------------------------------------------------
def guardar_solicitud(
    legajo,
    nombre,
    area,
    fecha_desde,
    fecha_hasta,
    dias,
    estado
):

    archivo = "solicitudes_vacaciones.csv"

    existe = os.path.exists(archivo)

    with open(
        archivo,
        "a",
        newline="",
        encoding="utf-8"
    ) as f:

        campos = [
            "legajo",
            "nombre",
            "area",
            "fecha_desde",
            "fecha_hasta",
            "dias",
            "estado"
        ]

        escritor = csv.DictWriter(
            f,
            fieldnames=campos
        )

        if not existe:
            escritor.writeheader()

        escritor.writerow({
            "legajo": legajo,
            "nombre": nombre,
            "area": area,
            "fecha_desde": fecha_desde,
            "fecha_hasta": fecha_hasta,
            "dias": dias,
            "estado": estado
        })

#---------------------------------------------------------------------------------------------
def hay_superposicion(
    fecha_desde_nueva,
    fecha_hasta_nueva
    ):

    archivo = "solicitudes_vacaciones.csv"

    if not os.path.exists(archivo):
        return False

    with open(
        archivo,
        newline="",
        encoding="utf-8"
    ) as f:

        lector = csv.DictReader(f)

        for solicitud in lector:

            if solicitud["estado"] != "APROBADA":
                continue

            fecha_desde_existente = datetime.strptime(
                solicitud["fecha_desde"],
                "%Y-%m-%d"
            )

            fecha_hasta_existente = datetime.strptime(
                solicitud["fecha_hasta"],
                "%Y-%m-%d"
            )

            if (
                fecha_desde_nueva <= fecha_hasta_existente
                and
                fecha_hasta_nueva >= fecha_desde_existente
            ):
                return True

    return False

#=============================================================================================
# FUNCIONES ASYNC
#=============================================================================================

async def recibir_dni(update, context):

    dni = update.message.text

    empleado = buscar_empleado(dni)

    if empleado is None:

        await update.message.reply_text(
            "Empleado no encontrado.\nIngrese nuevamente DNI o Legajo:"
        )

        return ESPERANDO_DNI
    
    context.user_data["dni"] = dni
    context.user_data["legajo"] = empleado["legajo"]
    context.user_data["nombre"] = empleado["nombre"]
    context.user_data["area"] = empleado["area"]
    context.user_data["saldo"] = int(empleado["dias_disponibles"])

    saldo = context.user_data["saldo"]

    if saldo == 0:

        await update.message.reply_text(
            "Solicitud RECHAZADA ❌\n\n"
            f"Empleado: {empleado['nombre']}\n"
            "No posee días de vacaciones disponibles."
        )

        await mostrar_menu(update)

        return MENU

    calendar, step = DetailedTelegramCalendar(
        min_date=date.today()
    ).build()   

    await update.message.reply_text(
        "Seleccione la fecha de inicio:",
        reply_markup=calendar
    )

    return CALENDARIO

#---------------------------------------------------------------------------------------------
async def recibir_dias(update, context):

    try:
        dias = int(update.message.text)

    except ValueError:

        await update.message.reply_text("Debe ingresar un número válido.")
        return ESPERANDO_DIAS
    
    fecha_str = context.user_data.get("fecha")

    if not fecha_str:
        await update.message.reply_text("Debe seleccionar una fecha primero.")
        return MENU

    fecha_inicio = datetime.strptime(fecha_str, "%Y-%m-%d")

    # Datos del usuario
    dni = context.user_data["dni"]
    legajo = context.user_data["legajo"]
    nombre = context.user_data["nombre"]
    saldo = context.user_data["saldo"]
    
    # Fechas
    fecha_hasta = sumar_dias_habiles(fecha_inicio,dias)
    fecha_reintegro = fecha_hasta + timedelta(days=1)
            
    if dias > saldo:

        # Para manetener trazabilizadad
        guardar_solicitud(
            legajo=legajo,
            nombre=nombre,
            area=context.user_data["area"],
            fecha_desde=fecha_inicio.strftime("%Y-%m-%d"),
            fecha_hasta=fecha_hasta.strftime("%Y-%m-%d"),
            dias=dias,
            estado="RECHAZADA"
        )

        await update.message.reply_text(
            f"Solicitud RECHAZADA ❌\n\n"
            f"Saldo disponible: {saldo} días\n"
            f"Días solicitados: {dias}\n\n"
            f"Motivo: saldo insuficiente."
        )

        context.user_data.clear()
        await mostrar_menu(update)
        return MENU
    
    if hay_superposicion(fecha_inicio,fecha_hasta):

        guardar_solicitud(
            legajo=legajo,
            nombre=nombre,
            area=context.user_data["area"],
            fecha_desde=fecha_inicio.strftime("%Y-%m-%d"),
            fecha_hasta=fecha_hasta.strftime("%Y-%m-%d"),
            dias=dias,
            estado="RECHAZADA"
            )

        await update.message.reply_text(
            "Solicitud RECHAZADA ❌\n\n"
            "Motivo: existe una superposición "
            "con una licencia ya aprobada."
        )
        
        context.user_data.clear()
        await mostrar_menu(update)
        return MENU
    
    saldo_restante = saldo - dias
    
    actualizar_saldo(legajo,saldo_restante)

    guardar_solicitud(
        legajo=legajo,
        nombre=nombre,
        area=context.user_data["area"],
        fecha_desde=fecha_inicio.strftime("%Y-%m-%d"),
        fecha_hasta=fecha_hasta.strftime("%Y-%m-%d"),
        dias=dias,
        estado="APROBADA"
        )

    await update.message.reply_text(
        f"Resumen de Solicitud\n\n"
        f"DNI: {dni}\n"
        f"Fecha inicio: {fecha_inicio.strftime('%d/%m/%Y')}\n"
        f"Fecha hasta: {fecha_hasta.strftime('%d/%m/%Y')}\n"
        f"Fecha de reintegro: {fecha_reintegro.strftime('%d/%m/%Y')}\n"
        f"Días hábiles solicitados: {dias}\n"
        f"Saldo restante: {saldo_restante}\n"   
        f"\nEstado: APROBADA ✅"
        )

    context.user_data.clear()
    return ConversationHandler.END

#---------------------------------------------------------------------------------------------
async def mostrar_menu(update):

    teclado = [
        ["Solicitar Vacaciones"],
        ["Salir"]
    ]

    reply_markup = ReplyKeyboardMarkup(
        teclado,
        resize_keyboard=True
    )

    await update.message.reply_text(
        "¿Qué desea hacer?",
        reply_markup=reply_markup
    )

#---------------------------------------------------------------------------------------------
async def start(update, context):

    await update.message.reply_text("Bienvenido al Sistema de Vacaciones")
    
    await mostrar_menu(update)
    
    return MENU

#---------------------------------------------------------------------------------------------
async def menu_principal(update, context):

    opcion = update.message.text

    if opcion == "Solicitar Vacaciones":

        await update.message.reply_text(
            "Ingrese DNI o Legajo:"
        )

        return ESPERANDO_DNI

    elif opcion == "Salir":

        await update.message.reply_text(
            "Gracias por utilizar el sistema.",
            reply_markup=ReplyKeyboardRemove()
        )

        return ConversationHandler.END

    return MENU

#---------------------------------------------------------------------------------------------
async def seleccionar_fecha(update, context):

    print("ENTRO A SELECCIONAR_FECHA")

    query = update.callback_query

    await query.answer()

    result, key, step = DetailedTelegramCalendar(
        min_date=date.today()
    ).process(query.data)

    if not result and key:

        await query.edit_message_text(
            f"Seleccione {step}",
            reply_markup=key
        )

        return CALENDARIO

    elif result:

        context.user_data["fecha"] = str(result)

        await query.edit_message_text(
            f"Fecha seleccionada: {result}"
        )

        await query.message.reply_text(
            "¿Cuántos días desea solicitar?"
        )

        return ESPERANDO_DIAS
    
#=============================================================================================
# MAIN
#=============================================================================================

conv_handler = ConversationHandler(
    entry_points=[
        CommandHandler("start", start)
    ],

    states={

        MENU: [
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            menu_principal
            )
        ],

        ESPERANDO_DNI: [
            MessageHandler(
                filters.TEXT & ~filters.COMMAND,
                recibir_dni
            )
        ],

        CALENDARIO: [
            CallbackQueryHandler(
                seleccionar_fecha
            )
        ],

        ESPERANDO_DIAS: [
            MessageHandler(
                filters.TEXT & ~filters.COMMAND,
                recibir_dias
            )
        ],
    },

    fallbacks=[]
)

app = Application.builder().token(TOKEN).build()

app.add_handler(conv_handler)

print("Bot iniciado...")

app.run_polling()