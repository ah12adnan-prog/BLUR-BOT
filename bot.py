import os
import json
import logging
from datetime import timedelta
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = int(os.getenv("GUILD_ID", "0"))
DATA_FILE = "blur_data.json"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("BLUR")

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            log.exception("Could not read data file")
    return {"warns": {}, "config": {}, "applications": {}}

data = load_data()

def save_data():
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def cfg(guild_id: int):
    return data["config"].setdefault(str(guild_id), {})

def is_staff():
    async def predicate(interaction: discord.Interaction):
        if interaction.guild is None:
            return False
        p = interaction.user.guild_permissions
        return p.administrator or p.manage_guild or p.moderate_members
    return app_commands.check(predicate)

class BlurBot(commands.Bot):
    async def setup_hook(self):
        if GUILD_ID:
            guild = discord.Object(id=GUILD_ID)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info("Synced commands to guild %s", GUILD_ID)
        else:
            await self.tree.sync()
            log.info("Synced global commands")

bot = BlurBot(command_prefix="!", intents=intents)

def embed(title: str, description: str = "", color: int = 0x183B2B):
    return discord.Embed(title=title, description=description, color=color)

async def send_log(guild: discord.Guild, title: str, description: str):
    channel_id = cfg(guild.id).get("log_channel")
    channel = guild.get_channel(channel_id) if channel_id else None
    if isinstance(channel, discord.TextChannel):
        try:
            await channel.send(embed=embed(title, description))
        except discord.HTTPException:
            log.exception("Could not send log")

@bot.event
async def on_ready():
    log.info("BLUR is online as %s (%s)", bot.user, bot.user.id)
    await bot.change_presence(activity=discord.Game(name="BLUR | MIRAGE CITY"))

@bot.event
async def on_member_join(member: discord.Member):
    settings = cfg(member.guild.id)
    channel_id = settings.get("welcome_channel")
    channel = member.guild.get_channel(channel_id) if channel_id else None
    if isinstance(channel, discord.TextChannel):
        e = embed("🏴 أهلاً بك في BLUR", f"نرحب بـ {member.mention}\\nاقرأ القوانين والتزم بتعليمات الإدارة.")
        e.set_thumbnail(url=member.display_avatar.url)
        e.set_footer(text="BLUR • MIRAGE CITY")
        await channel.send(embed=e)

@bot.event
async def on_message(message: discord.Message):
    if message.author.bot or not message.guild:
        return
    await bot.process_commands(message)

@bot.tree.command(name="setup", description="إنشاء قنوات ورتب BLUR الأساسية")
@app_commands.guild_only()
@is_staff()
async def setup(interaction: discord.Interaction):
    guild = interaction.guild
    await interaction.response.defer(ephemeral=True)
    created = []

    role_specs = [
        ("BLUR | قائد", discord.Permissions(administrator=True), discord.Color.dark_green()),
        ("BLUR | نائب", discord.Permissions(manage_messages=True, moderate_members=True, kick_members=True), discord.Color.green()),
        ("BLUR | مسؤول", discord.Permissions(manage_messages=True, moderate_members=True), discord.Color.dark_teal()),
        ("BLUR | عضو", discord.Permissions.none(), discord.Color.light_grey()),
    ]
    for name, perms, color in role_specs:
        if not discord.utils.get(guild.roles, name=name):
            await guild.create_role(name=name, permissions=perms, color=color, reason="BLUR setup")
            created.append(f"رتبة: {name}")

    category = discord.utils.get(guild.categories, name="🏴 BLUR")
    if category is None:
        category = await guild.create_category("🏴 BLUR")
        created.append("تصنيف القنوات: 🏴 BLUR")

    channel_specs = [
        ("الاعلانات", "إعلانات وتحديثات العصابة"),
        ("القوانين", "قوانين عصابة BLUR"),
        ("الترحيب", "ترحيب بالأعضاء الجدد"),
        ("سجل-الإدارة", "سجل إجراءات الإدارة"),
        ("التقديم", "طلبات الانضمام إلى BLUR"),
    ]
    for name, topic in channel_specs:
        if not discord.utils.get(guild.text_channels, name=name):
            await guild.create_text_channel(name, category=category, topic=topic)
            created.append(f"قناة: #{name}")

    settings = cfg(guild.id)
    welcome = discord.utils.get(guild.text_channels, name="الترحيب")
    logs = discord.utils.get(guild.text_channels, name="سجل-الإدارة")
    if welcome:
        settings["welcome_channel"] = welcome.id
    if logs:
        settings["log_channel"] = logs.id
    save_data()
    summary = "\n".join(f"• {x}" for x in created) if created else "كل القنوات والرتب الأساسية موجودة مسبقاً."
    await interaction.followup.send(embed=embed("تم تجهيز BLUR", summary), ephemeral=True)

@bot.tree.command(name="setwelcome", description="تحديد قناة الترحيب")
@app_commands.describe(channel="القناة التي ستظهر فيها رسائل الترحيب")
@app_commands.guild_only()
@is_staff()
async def setwelcome(interaction: discord.Interaction, channel: discord.TextChannel):
    cfg(interaction.guild_id)["welcome_channel"] = channel.id
    save_data()
    await interaction.response.send_message(f"تم تحديد {channel.mention} كقناة ترحيب.", ephemeral=True)

@bot.tree.command(name="setlogs", description="تحديد قناة سجل الإدارة")
@app_commands.describe(channel="قناة السجلات")
@app_commands.guild_only()
@is_staff()
async def setlogs(interaction: discord.Interaction, channel: discord.TextChannel):
    cfg(interaction.guild_id)["log_channel"] = channel.id
    save_data()
    await interaction.response.send_message(f"تم تحديد {channel.mention} كسجل للإدارة.", ephemeral=True)

@bot.tree.command(name="announce", description="إرسال إعلان رسمي باسم BLUR")
@app_commands.describe(title="عنوان الإعلان", message="نص الإعلان", channel="القناة المستهدفة")
@app_commands.guild_only()
@is_staff()
async def announce(interaction: discord.Interaction, title: str, message: str, channel: Optional[discord.TextChannel] = None):
    target = channel or interaction.channel
    e = embed(f"🏴 {title}", message)
    e.set_footer(text="BLUR • MIRAGE CITY")
    await target.send(embed=e)
    await interaction.response.send_message("تم إرسال الإعلان.", ephemeral=True)

@bot.tree.command(name="warn", description="تسجيل تحذير على عضو")
@app_commands.describe(member="العضو", reason="سبب التحذير")
@app_commands.guild_only()
@is_staff()
async def warn(interaction: discord.Interaction, member: discord.Member, reason: str):
    key = f"{interaction.guild_id}:{member.id}"
    data["warns"].setdefault(key, []).append({"reason": reason, "by": interaction.user.id})
    save_data()
    await interaction.response.send_message(embed=embed("⚠️ تم تسجيل تحذير", f"العضو: {member.mention}\nالسبب: {reason}"), ephemeral=True)
    await send_log(interaction.guild, "تحذير جديد", f"{member.mention} — بواسطة {interaction.user.mention}\nالسبب: {reason}")

@bot.tree.command(name="warns", description="عرض تحذيرات عضو")
@app_commands.describe(member="العضو")
@app_commands.guild_only()
@is_staff()
async def warns(interaction: discord.Interaction, member: discord.Member):
    entries = data["warns"].get(f"{interaction.guild_id}:{member.id}", [])
    desc = "\n".join(f"{i+1}. {w['reason']}" for i, w in enumerate(entries)) or "لا توجد تحذيرات مسجلة."
    await interaction.response.send_message(embed=embed(f"تحذيرات {member}", desc), ephemeral=True)

@bot.tree.command(name="clearwarns", description="مسح تحذيرات عضو")
@app_commands.describe(member="العضو")
@app_commands.guild_only()
@is_staff()
async def clearwarns(interaction: discord.Interaction, member: discord.Member):
    data["warns"].pop(f"{interaction.guild_id}:{member.id}", None)
    save_data()
    await interaction.response.send_message(f"تم مسح تحذيرات {member.mention}.", ephemeral=True)

@bot.tree.command(name="timeout", description="إسكات عضو لمدة محددة بالدقائق")
@app_commands.describe(member="العضو", minutes="المدة بالدقائق", reason="السبب")
@app_commands.guild_only()
@is_staff()
async def timeout_member(interaction: discord.Interaction, member: discord.Member, minutes: app_commands.Range[int, 1, 40320], reason: str):
    await member.timeout(timedelta(minutes=minutes), reason=reason)
    await interaction.response.send_message(f"تم إسكات {member.mention} لمدة {minutes} دقيقة.", ephemeral=True)
    await send_log(interaction.guild, "إسكات عضو", f"{member.mention}\nالمدة: {minutes} دقيقة\nالسبب: {reason}")

@bot.tree.command(name="kick", description="طرد عضو من السيرفر")
@app_commands.describe(member="العضو", reason="السبب")
@app_commands.guild_only()
@is_staff()
async def kick_member(interaction: discord.Interaction, member: discord.Member, reason: str):
    await member.kick(reason=reason)
    await interaction.response.send_message(f"تم طرد {member} من السيرفر.", ephemeral=True)
    await send_log(interaction.guild, "طرد عضو", f"{member} — بواسطة {interaction.user.mention}\nالسبب: {reason}")

@bot.tree.command(name="ban", description="حظر عضو من السيرفر")
@app_commands.describe(member="العضو", reason="السبب")
@app_commands.guild_only()
@is_staff()
async def ban_member(interaction: discord.Interaction, member: discord.Member, reason: str):
    await member.ban(reason=reason, delete_message_days=0)
    await interaction.response.send_message(f"تم حظر {member}.", ephemeral=True)
    await send_log(interaction.guild, "حظر عضو", f"{member} — بواسطة {interaction.user.mention}\nالسبب: {reason}")

@bot.tree.command(name="unban", description="فك حظر عضو باستخدام ID")
@app_commands.describe(user_id="معرف المستخدم")
@app_commands.guild_only()
@is_staff()
async def unban_member(interaction: discord.Interaction, user_id: str):
    try:
        user = await bot.fetch_user(int(user_id))
        await interaction.guild.unban(user)
        await interaction.response.send_message(f"تم فك الحظر عن {user}.", ephemeral=True)
    except (ValueError, discord.NotFound):
        await interaction.response.send_message("لم أجد مستخدماً محظوراً بهذا المعرف.", ephemeral=True)

@bot.tree.command(name="clear", description="حذف عدد من الرسائل")
@app_commands.describe(amount="عدد الرسائل (1 إلى 100)")
@app_commands.guild_only()
@is_staff()
async def clear_messages(interaction: discord.Interaction, amount: app_commands.Range[int, 1, 100]):
    await interaction.response.defer(ephemeral=True)
    deleted = await interaction.channel.purge(limit=amount)
    await interaction.followup.send(f"تم حذف {len(deleted)} رسالة.", ephemeral=True)

@bot.tree.command(name="userinfo", description="عرض معلومات عضو")
@app_commands.describe(member="العضو")
@app_commands.guild_only()
async def userinfo(interaction: discord.Interaction, member: Optional[discord.Member] = None):
    member = member or interaction.user
    e = embed(f"معلومات {member.display_name}")
    e.set_thumbnail(url=member.display_avatar.url)
    e.add_field(name="المعرف", value=str(member.id), inline=False)
    e.add_field(name="تاريخ الانضمام", value=discord.utils.format_dt(member.joined_at, style="D") if member.joined_at else "غير معروف")
    e.add_field(name="الرتب", value=", ".join(r.mention for r in member.roles[1:]) or "لا توجد")
    await interaction.response.send_message(embed=e, ephemeral=True)

@bot.tree.command(name="rank", description="عرض رتبك داخل BLUR")
@app_commands.guild_only()
async def rank(interaction: discord.Interaction):
    roles = [r.mention for r in interaction.user.roles if r.name.startswith("BLUR |")]
    await interaction.response.send_message(embed=embed("🏴 رتب BLUR", "\n".join(roles) or "لا توجد لك رتبة BLUR حالياً."), ephemeral=True)

class TicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="فتح تذكرة", style=discord.ButtonStyle.success, emoji="🎫", custom_id="blur:ticket")
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        existing = discord.utils.get(guild.text_channels, name=f"ticket-{interaction.user.id}")
        if existing:
            await interaction.response.send_message(f"لديك تذكرة مفتوحة: {existing.mention}", ephemeral=True)
            return
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        }
        staff_role = discord.utils.get(guild.roles, name="BLUR | مسؤول") or discord.utils.get(guild.roles, name="BLUR | نائب")
        if staff_role:
            overwrites[staff_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        ch = await guild.create_text_channel(f"ticket-{interaction.user.id}", overwrites=overwrites, topic=f"BLUR ticket for {interaction.user}")
        await ch.send(f"{interaction.user.mention} أهلاً بك. اكتب طلبك هنا، وسيتم الرد عليك من الإدارة.", view=CloseTicketView())
        await interaction.response.send_message(f"تم فتح تذكرتك: {ch.mention}", ephemeral=True)

class CloseTicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="إغلاق التذكرة", style=discord.ButtonStyle.danger, emoji="🔒", custom_id="blur:close_ticket")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_channels:
            staff = discord.utils.get(interaction.guild.roles, name="BLUR | مسؤول")
            deputy = discord.utils.get(interaction.guild.roles, name="BLUR | نائب")
            if not any(r in interaction.user.roles for r in (staff, deputy) if r):
                await interaction.response.send_message("هذا الزر للإدارة فقط.", ephemeral=True)
                return
        await interaction.response.send_message("سيتم إغلاق التذكرة خلال لحظات.")
        await interaction.channel.delete(reason=f"Ticket closed by {interaction.user}")

@bot.tree.command(name="ticketpanel", description="نشر لوحة فتح التذاكر")
@app_commands.guild_only()
@is_staff()
async def ticketpanel(interaction: discord.Interaction):
    e = embed("🎫 تواصل مع إدارة BLUR", "اضغط الزر بالأسفل لفتح تذكرة خاصة مع الإدارة.")
    await interaction.channel.send(embed=e, view=TicketView())
    await interaction.response.send_message("تم نشر لوحة التذاكر.", ephemeral=True)

class ApplyModal(discord.ui.Modal, title="طلب الانضمام إلى BLUR"):
    player_name = discord.ui.TextInput(label="اسمك في Mirage City", max_length=60)
    age = discord.ui.TextInput(label="عمرك", max_length=3)
    experience = discord.ui.TextInput(label="خبرتك في اللعبة", style=discord.TextStyle.paragraph, max_length=500)
    reason = discord.ui.TextInput(label="لماذا تريد الانضمام؟", style=discord.TextStyle.paragraph, max_length=500)

    async def on_submit(self, interaction: discord.Interaction):
        channel_id = cfg(interaction.guild.id).get("application_channel")
        channel = interaction.guild.get_channel(channel_id) if channel_id else discord.utils.get(interaction.guild.text_channels, name="التقديم")
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("قناة التقديم غير محددة. استخدم /setapplications أولاً.", ephemeral=True)
            return
        e = embed("📨 طلب انضمام جديد", f"**المتقدم:** {interaction.user.mention}\n**اسم اللعبة:** {self.player_name.value}\n**العمر:** {self.age.value}\n**الخبرة:** {self.experience.value}\n**سبب الانضمام:** {self.reason.value}")
        await channel.send(embed=e, view=ApplicationReviewView(interaction.user.id))
        await interaction.response.send_message("تم إرسال طلبك إلى إدارة BLUR.", ephemeral=True)

class ApplicationReviewView(discord.ui.View):
    def __init__(self, applicant_id: int):
        super().__init__(timeout=None)
        self.applicant_id = applicant_id

    @discord.ui.button(label="قبول", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_roles:
            await interaction.response.send_message("هذا الإجراء للإدارة فقط.", ephemeral=True)
            return
        member = interaction.guild.get_member(self.applicant_id)
        role = discord.utils.get(interaction.guild.roles, name="BLUR | عضو")
        if member and role:
            await member.add_roles(role, reason="BLUR application accepted")
        await interaction.response.send_message("تم قبول الطلب وإضافة رتبة العضو إن كان متاحاً.")
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

    @discord.ui.button(label="رفض", style=discord.ButtonStyle.danger)
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_roles:
            await interaction.response.send_message("هذا الإجراء للإدارة فقط.", ephemeral=True)
            return
        await interaction.response.send_message("تم رفض الطلب.")
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

@bot.tree.command(name="applypanel", description="نشر لوحة التقديم للعصابة")
@app_commands.guild_only()
@is_staff()
async def applypanel(interaction: discord.Interaction):
    e = embed("🏴 التقديم إلى BLUR", "هل ترغب بالانضمام؟ اضغط الزر واملأ نموذج التقديم.")
    view = discord.ui.View(timeout=None)
    button = discord.ui.Button(label="تقديم طلب", style=discord.ButtonStyle.primary, emoji="📨")
    async def callback(i: discord.Interaction):
        await i.response.send_modal(ApplyModal())
    button.callback = callback
    view.add_item(button)
    await interaction.channel.send(embed=e, view=view)
    await interaction.response.send_message("تم نشر لوحة التقديم.", ephemeral=True)

@bot.tree.command(name="setapplications", description="تحديد قناة استقبال طلبات الانضمام")
@app_commands.describe(channel="قناة استقبال الطلبات")
@app_commands.guild_only()
@is_staff()
async def setapplications(interaction: discord.Interaction, channel: discord.TextChannel):
    cfg(interaction.guild_id)["application_channel"] = channel.id
    save_data()
    await interaction.response.send_message(f"تم تحديد {channel.mention} لاستقبال الطلبات.", ephemeral=True)

@bot.event
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    log.error("Application command error: %s", error)
    message = "حدث خطأ أثناء تنفيذ الأمر. تأكد من صلاحيات البوت ورتبته."
    if isinstance(error, app_commands.CheckFailure):
        message = "هذا الأمر مخصص للإدارة."
    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
    except discord.HTTPException:
        pass

if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN is missing. Copy .env.example to .env and add your bot token.")

bot.run(TOKEN)
