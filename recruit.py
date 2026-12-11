import json
import logging
import os
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "recruit_config.json"

DEFAULT_CONFIG = {
    "recruit_role_id": 1578438845244907621,
    "team_name": "乛 Team Vxr",
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("recruit_bot")


def save_config(config: dict) -> None:
    try:
        with CONFIG_FILE.open("w", encoding="utf-8") as file:
            json.dump(config, file, indent=2, ensure_ascii=False)
    except OSError:
        logger.exception("Could not save config to %s", CONFIG_FILE)
        raise


def load_config() -> tuple[int, str]:
    try:
        with CONFIG_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        save_config(DEFAULT_CONFIG)
        data = {}
    except (OSError, json.JSONDecodeError):
        logger.exception("Could not load config from %s; using defaults", CONFIG_FILE)
        data = {}

    if not isinstance(data, dict):
        logger.warning("Config must be a JSON object; using defaults")
        data = {}

    role_id = data.get("recruit_role_id", DEFAULT_CONFIG["recruit_role_id"])
    if isinstance(role_id, bool):
        role_id = DEFAULT_CONFIG["recruit_role_id"]
    try:
        role_id = int(role_id)
        if role_id <= 0:
            raise ValueError
    except (TypeError, ValueError):
        logger.warning("Invalid recruit_role_id; using default")
        role_id = DEFAULT_CONFIG["recruit_role_id"]

    team_name = data.get("team_name", DEFAULT_CONFIG["team_name"])
    if not isinstance(team_name, str) or not team_name.strip():
        logger.warning("Invalid team_name; using default")
        team_name = DEFAULT_CONFIG["team_name"]

    return role_id, team_name


RECRUIT_ROLE_ID, TEAM_NAME = load_config()
BOT_TOKEN = os.getenv("DISCORD_TOKEN")

intents = discord.Intents.default()
intents.members = True


class RecruitBot(commands.Bot):
    def __init__(self) -> None:
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self) -> None:
        try:
            synced = await self.tree.sync()
            logger.info("Synced %d command(s)", len(synced))
        except discord.HTTPException:
            logger.exception("Failed to sync application commands")


bot = RecruitBot()


@bot.tree.command(name="recruit", description="Recruit a user into the team")
@app_commands.guild_only()
@app_commands.default_permissions(manage_roles=True)
@app_commands.checks.has_permissions(manage_roles=True)
@app_commands.describe(user="Select the user to recruit")
async def recruit(interaction: discord.Interaction, user: discord.Member) -> None:
    guild = interaction.guild
    if guild is None:
        await interaction.response.send_message(
            "Use this command inside a server.", ephemeral=True
        )
        return

    if user.bot:
        await interaction.response.send_message(
            "Bots cannot be recruited.", ephemeral=True
        )
        return

    role = guild.get_role(RECRUIT_ROLE_ID)
    if role is None:
        logger.error("Recruit role %d was not found in guild %d", RECRUIT_ROLE_ID, guild.id)
        await interaction.response.send_message(
            "The recruit role is not configured correctly. Please contact an administrator.",
            ephemeral=True,
        )
        return

    await interaction.response.defer()

    try:
        await user.add_roles(
            role,
            reason=f"Recruited into {TEAM_NAME} by {interaction.user}",
        )
    except (discord.Forbidden, discord.HTTPException):
        logger.exception("Could not assign role %d to user %d", role.id, user.id)
        await interaction.followup.send(
            "I couldn't assign the recruit role. Check my role hierarchy and permissions."
        )
        return

    logger.info("%s recruited %s into %s", interaction.user, user, TEAM_NAME)
    await interaction.followup.send(
        f"✅ {user.mention} recruited into **{TEAM_NAME}**!"
    )


@recruit.error
async def on_recruit_error(
    interaction: discord.Interaction,
    error: app_commands.AppCommandError,
) -> None:
    logger.error(
        "Recruit command failed",
        exc_info=(type(error), error, error.__traceback__),
    )

    if isinstance(error, app_commands.MissingPermissions):
        message = "You need the **Manage Roles** permission to use this command."
    else:
        message = "The command failed. Please try again or contact an administrator."

    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
    except discord.HTTPException:
        logger.exception("Could not send recruit command error response")


@bot.event
async def on_ready() -> None:
    logger.info("Logged in as %s (ID: %s)", bot.user, bot.user.id if bot.user else "unknown")


if __name__ == "__main__":
    if not BOT_TOKEN:
        raise SystemExit("DISCORD_TOKEN environment variable is not set.")

    bot.run(BOT_TOKEN)
