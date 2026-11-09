import io
import json
import math
import os
import secrets
import sqlite3
import re

try:
    import psycopg2
    from psycopg2.extras import DictCursor
except ImportError:
    psycopg2 = None
    DictCursor = None

from datetime import datetime
from functools import wraps

import pandas as pd
from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib import colors
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = os.path.dirname(__file__)
DB_PATH = os.path.join(BASE_DIR, "sociometry.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

ADMIN_EMAIL = os.environ.get("SOCIOMETRY_ADMIN_EMAIL", "admin@example.com").lower().strip()
ADMIN_PASSWORD = os.environ.get("SOCIOMETRY_ADMIN_PASSWORD", "admin123")
ADMIN_PASSWORD_HASH = generate_password_hash(ADMIN_PASSWORD) if ADMIN_PASSWORD else None

app = Flask(__name__)
# Fejlesztői alapkulcs: helyi PyCharm-futtatáshoz használható, így nem kell
# minden indítás előtt környezeti változót beállítani.
# Éles (Render/production) környezetben MINDIG állíts be saját, véletlenszerű
# FLASK_SECRET_KEY értéket környezeti változóként; ezt a fejlesztői kulcsot ne használd!
app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY",
    "sociometry-local-development-secret-key-change-before-production-2026",
)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "").lower() in {"1", "true", "yes"},
)


def get_csrf_token():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


@app.before_request
def protect_post_requests_with_csrf():
    if request.method == "POST":
        expected = session.get("csrf_token", "")
        supplied = request.form.get("csrf_token", "")
        if not expected or not supplied or not secrets.compare_digest(expected, supplied):
            return t("csrf_error"), 400

TEXTS = {
    "hu": {
        "app_name": "Szociometria",
        "admin_login": "Admin bejelentkezés",
        "email": "Email",
        "password": "Jelszó",
        "login": "Belépés",
        "logout": "Kijelentkezés",
        "dashboard": "Admin felület",
        "questionnaires": "Kérdéssorok",
        "rosters": "Névsorok",
        "measurements": "Mérések",
        "upload": "Feltöltés",
        "name": "Név",
        "create_measurement": "Új mérés létrehozása",
        "wizard_step_1": "1. Alapadatok",
        "wizard_step_2": "2. Kérdések besorolása",
        "wizard_next": "Tovább a kérdésekhez",
        "wizard_back": "Vissza az alapadatokhoz",
        "wizard_help": "Válaszd ki a méréshez tartozó kérdéssort és névsort. A következő lépésben minden kérdést sorolj be rokonszenvi vagy funkciókérdésként.",
        "question_preview": "Kérdések előnézete és besorolása",
        "question_type": "Kérdéstípus",
        "sympathy_question": "Rokonszenvi kérdés",
        "functional_question": "Funkciókérdés",
        "select_questionnaire_first": "Először válassz kérdéssort az alapadatoknál.",
        "roster_preview": "Névsor előnézete",
        "roster_count": "résztvevő",
        "no_questionnaires": "Még nincs feltöltött kérdéssor.",
        "no_rosters": "Még nincs feltöltött névsor.",
        "wizard_validation": "Minden kérdéshez válassz kérdéstípust.",
        "invalid_measurement_setup": "Ellenőrizd a mérés nevét, a kérdéssort, a névsort, az azonosítót és a jelszót.",
        "questionnaire": "Kérdéssor",
        "roster": "Névsor",
        "measurement_name": "Mérés neve",
        "user_identifier": "Felhasználói azonosító",
        "user_password": "Felhasználói jelszó",
        "save": "Mentés",
        "sociogram_indices": "Szociogram kérdések indexei (pl. 1,3,5)",
        "go_to_user": "Felhasználói felület",
        "instruction": "Kérlek válaszolj pontosan három csapattársad nevével. Magadat ne válaszd!",
        "your_name": "Saját név",
        "submit": "Beküldés",
        "results": "Eredmények",
        "download_excel": "Excel letöltés",
        "download_pdf": "PDF letöltés",
        "sociogram": "Szociogram",
        "language": "Nyelv",
        "theme": "Téma",
        "dark": "Sötét",
        "light": "Világos",
        "user_login": "Felhasználói bejelentkezés",
        "identifier": "Azonosító",
        "open_measurement": "Kérdőív megnyitása",
        "back_dashboard": "Vissza a dashboardra",
        "tab_overview": "Áttekintés",
        "tab_individual": "Egyéni riport",
        "tab_team": "Csapatriport",
        "tab_professional": "Szakmai riport",
        "subgroups_title": "Kapcsolati alcsoportok feltárása",
        "subgroups_description": "A besorolás a rokonszenvi választások súlyozott, irányítatlan hálózatából készül. A klaszterek hálózati mintázatokat jeleznek, nem baráti társaságokat vagy rögzült szerepeket bizonyítanak.",
        "team_network_map": "Csapathálózati térkép",
        "team_network_map_note": "A színek az algoritmus által feltárt alcsoportokat jelölik. A nyilak a választások irányát, az élek a csoportok közötti kapcsolatokat mutatják.",
        "modularity": "Modularitás (Q)",
        "subgroup": "alcsoport",
        "members": "Tagok",
        "internal_weight": "Belső súlyozott kapcsolatok",
        "internal_density": "Belső sűrűség",
        "between_groups": "Kapcsolatok az alcsoportok között",
        "weighted_connections": "súlyozott kapcsolat",
        "no_bridges": "A feltárt alcsoportok között a vizsgált hálózatban nem látható közvetlen kapcsolat.",
        "isolated_participants": "A rokonszenvi hálózatban kapcsolat nélküli résztvevők",
        "unclustered_participants": "Alcsoportba nem sorolt, de kapcsolattal rendelkező résztvevők",
        "method": "Módszer",
        "exploratory_warning": "A klaszterezés feltáró algoritmus; kis létszámú vagy hiányosan kitöltött mérésnél különösen óvatosan értelmezendő.",
        "no_network_for_groups": "Nincs értékelhető kapcsolati háló az alcsoportok feltárásához.",
        "no_distinct_groups": "A hálózat alapján nem különül el megbízhatóan több, értelmezhető alcsoport. A kapcsolatok inkább egyetlen hálózatot vagy gyenge tagolódást mutatnak.",
        "groups_found": "A hálózatban több, egymástól részben elkülönülő kapcsolati alcsoport rajzolódik ki. Az eredmény feltáró jellegű, és a szakmai értelmezéshez további információ szükséges.",
        "group_color": "Alcsoport",
        "unclustered": "Nem besorolt",
        "isolates": "Kapcsolat nélküli",
        "one_way": "Egyirányú választás",
        "mutual": "Kölcsönös kapcsolat",
        "no_sociogram": "Nincs kijelölt rokonszenvi kérdés, ezért csapathálózati térkép nem készíthető.",
        "community_method": "Súlyozott, irányítatlan rokonszenvi háló; determinisztikus greedy modularity összevonás.",
        "overview_quick": "Gyors áttekintés",
        "submissions": "Kitöltések",
        "participants": "Résztvevők",
        "sympathy_questions": "Rokonszenvi kérdések",
        "functional_questions": "Funkciókérdések",
        "overview_hint": "Válassz riportfület a részletes elemzéshez. A mutatók a kiválasztott mérés adataiból készülnek.",
        "aggregated_indicators": "Összesített mutatók",
        "no_calculable_network": "Nincs számítható hálózat.",
        "individual_report_title": "Egyéni sportolói riport",
        "individual_report_hint": "Válassz résztvevőt. A táblázatok a sportolóhoz beérkező választásokat és a rokonszenvi hálózatban elfoglalt leíró pozícióját mutatják.",
        "select_athlete": "Sportoló kiválasztása",
        "individual_profile": "Egyéni kapcsolati profil",
        "select_athlete_hint": "Válassz sportolót a részletes profil megtekintéséhez.",
        "incoming_voters": "Beérkező választók",
        "weighted_incoming": "Súlyozott beérkező választások",
        "outgoing_targets": "Kimenő választások",
        "mutual_relationships": "Kölcsönös kapcsolatok",
        "direct_network": "Közvetlen kapcsolati háló",
        "direct_network_hint": "A kiválasztott sportoló és azok a csapattársak láthatók, akik között legalább egy közvetlen választás van. A nyilak iránya a választás irányát jelöli.",
        "received_from": "Kitől kapott választást?",
        "selected_by": "Kit választott?",
        "mutual_contacts": "Kölcsönös kapcsolatok",
        "data_interpretation": "Adatalapú értelmezési szempontok",
        "profile_scope_note": "A profil a rokonszenvi hálózatban megjelenő választásokat írja le.",
        "no_sympathy_question": "Nincs kijelölt rokonszenvi kérdés, ezért egyéni kapcsolati háló nem készíthető.",
        "incoming_score_title": "Beérkező választások és kísérleti összetett pontszám",
        "incoming_score_hint": "A súlyozott értékek a több kérdésben ismétlődő választásokat is figyelembe veszik. A kísérleti összetett pontszám nem validált klasszikus jelentőségindex.",
        "no_person_data": "Nincs személyi adat.",
        "network_position": "Hálózati pozíció és központisági mutatók",
        "network_position_hint": "A közvetítői és közelségi központiság hálózati leíró mutatók, nem pszichológiai diagnózisok vagy validált személyiségtípusok.",
        "no_sympathy_network": "Nincs kijelölt rokonszenvi hálózat.",
        "professional_interpretation": "Szakmai értelmezés – rokonszenvi háló",
        "no_interpretation": "Nincs kijelölt rokonszenvi kérdés, ezért nincs külön értelmezés.",
        "network_roles": "Hálózati szerepek és strukturális jelzések",
        "network_roles_hint": "A táblázat a rokonszenvi hálózat szerkezetét írja le. A jelzések további szakmai vizsgálati szempontokat adhatnak, de önmagukban nem alapoznak meg diagnózist vagy személyiségre vonatkozó következtetést.",
        "professional_considerations": "Javasolt szakmai feldolgozási szempontok",
        "consideration_1": "Az esetleges izolációs jelzéseket egyéni beszélgetéssel és további megfigyeléssel érdemes ellenőrizni.",
        "consideration_2": "Az alcsoportok és a köztük lévő kapcsolatok értelmezésekor a pályán kívüli és pályán belüli helyzeteket is figyelembe kell venni.",
        "consideration_3": "A közvetítői pozíció nem feltétlenül jelent vezetői szerepet; a sportoló saját élményével és a csapat működésével együtt értelmezendő.",
        "consideration_4": "Beavatkozás előtt célszerű az eredményeket az edzői stábbal és – megfelelő keretek között – a sportolókkal is egyeztetni.",
        "home_admin_description": "Admin: kérdéssor, névsor és mérés összeállítása, szociogramok és mutatók megtekintése.",
        "home_user_description": "Felhasználó: egy konkrét mérés kitöltése három csapattárs kiválasztásával.",
        "theme_toggle": "Téma váltása",
        "language_hu": "Magyar",
        "language_en": "Angol",
        "no_choices": "Nincs ilyen választás a vizsgált hálózatban.",
        "no_network_data": "Nincs elérhető hálózati adat.",
        "isolated_status": "Izolált a vizsgált hálózatban",
        "mutual_status": "Van kölcsönös kapcsolata",
        "connected_status": "Van kapcsolata, de kölcsönösség nem látható",
        "note_isolated": "A vizsgált rokonszenvi hálózatban nem látható beérkező vagy kimenő kapcsolat.",
        "note_no_incoming": "A vizsgált kérdésekben nem kapott beérkező rokonszenvi választást; ezt érdemes más információkkal együtt, óvatosan értelmezni.",
        "note_high_incoming": "A beérkező választók száma meghaladja a csoportátlagot egy szórással; ez a mérésben viszonylag sok társas választást jelez.",
        "note_typical_incoming": "A beérkező választások száma önmagában nem jelez kiugró pozíciót a csoporton belül.",
        "note_mutual": "Legalább egy kölcsönös választás megjelenik a hálózatban.",
        "note_no_mutual": "A kiválasztott kérdések összesítésében nem jelenik meg kölcsönös választás.",
        "mutual_in_questions": "kérdésben",
        "mutual_label": "kölcsönös",
        "metric_low": "alacsony",
        "metric_medium": "közepes",
        "metric_high": "magas",
        "invalid_login": "Hibás belépési adatok.",
        "invalid_user_login": "Hibás felhasználói adatok.",
        "questionnaire_uploaded": "Kérdéssor feltöltve.",
        "roster_uploaded": "Névsor feltöltve.",
        "measurement_created": "Mérés létrehozva.",
        "measurement_status": "Állapot",
        "status_draft": "Piszkozat",
        "status_active": "Aktív",
        "status_closed": "Lezárt",
        "status_archived": "Archivált",
        "submitted_count": "Kitöltve",
        "missing_count": "Hiányzik",
        "manage": "Kezelés",
        "change_status": "Állapot mentése",
        "duplicate_measurement": "Mérés másolása",
        "new_measurement_name": "Új mérés neve",
        "new_user_identifier": "Új felhasználói azonosító",
        "new_user_password": "Új felhasználói jelszó",
        "duplicate_created": "A mérés másolata piszkozatként létrejött.",
        "status_updated": "A mérés állapota frissült.",
        "measurement_deleted": "Az üres mérés törölve lett.",
        "delete_empty_only": "Csak olyan mérés törölhető, amelyhez még nem érkezett válasz.",
        "delete_measurement": "Üres mérés törlése",
        "confirm_delete": "Biztosan törlöd ezt a mérést? Ez a művelet nem vonható vissza.",
        "active_only": "Ez a mérés jelenleg nem aktív, ezért nem tölthető ki.",
        "error_prefix": "Hiba",
        "already_submitted": "Ehhez a névhez már érkezett kitöltés.",
        "submission_saved": "Sikeres beküldés.",
        "at_least_four_names": "Legalább 4 név szükséges.",
        "empty_questionnaire": "A kérdéssor fájl üres.",
        "report_tabs_label": "Riportfülek",
        "people": "fő",
        "sociogram_legend": "Jelmagyarázat: szürke = egyirányú, zöld = egyszeres kölcsönös, narancs = kétszeres kölcsönös, piros = háromszoros vagy több kölcsönös.",
        "functional_question_note": "Ez funkciókérdés, ezért itt nem jelenítünk külön szociogramot.",
        "combined_sociogram": "Összesített szociogram",
        "combined_sociogram_note": "A kijelölt rokonszenvi kérdések összesített hálózata.",
        "pdf_report_title": "Szociometriai riport",
        "pdf_sympathy_title": "Rokonszenvi háló mutatói",
        "pdf_interpretation_title": "Rövid értelmezés",
        "pdf_sociogram_title": "Összesített szociogram",
        "pdf_legend": "Jelmagyarázat: szürke = egyirányú, zöld = egyszeres kölcsönös, narancs = kétszeres kölcsönös (dupla vonal), piros = háromszoros vagy több kölcsönös.",
        "pdf_no_sociogram": "Nincs kijelölt rokonszenvi kérdés a PDF szociogram részéhez.",
        "self_choice_error": "Magadat nem választhatod.",
        "invalid_respondent": "A kiválasztott név nem szerepel a mérés névsorában.",
        "invalid_choice": "Csak a mérés névsorában szereplő csapattárs választható.",
        "csrf_error": "A biztonsági űrlapazonosító lejárt vagy hiányzik. Frissítsd az oldalt, majd próbáld újra.",
        "exact_three_error": "Pontosan 3 nevet kell választani.",
        "not_found": "Nem található.",
        "participant_not_found": "A résztvevő nem található.",
        "no_sympathy_network_selected": "Nincs kijelölt rokonszenvi hálózat.",
        "pdf_image_unavailable": "A szociogram képe ebben a futtatási környezetben nem érhető el (a matplotlib hiányzik).",
        "respondent": "Kitöltő", "submitted": "Beküldés ideje",
        "excel_summary": "Összesítés", "excel_responses": "Válaszok", "excel_name_summary": "Személyi összesítés", "excel_roles": "Hálózati szerepek", "excel_question_breakdown": "Kérdésenkénti bontás",
    },
    "en": {
        "app_name": "Sociometry",
        "admin_login": "Admin login",
        "email": "Email",
        "password": "Password",
        "login": "Login",
        "logout": "Logout",
        "dashboard": "Admin dashboard",
        "questionnaires": "Question sets",
        "rosters": "Rosters",
        "measurements": "Measurements",
        "upload": "Upload",
        "name": "Name",
        "create_measurement": "Create new measurement",
        "wizard_step_1": "1. Basic details",
        "wizard_step_2": "2. Classify questions",
        "wizard_next": "Continue to questions",
        "wizard_back": "Back to basic details",
        "wizard_help": "Choose the question set and roster for this measurement. In the next step, classify every question as a sympathy or functional question.",
        "question_preview": "Question preview and classification",
        "question_type": "Question type",
        "sympathy_question": "Sympathy question",
        "functional_question": "Functional question",
        "select_questionnaire_first": "Select a question set in the basic details step first.",
        "roster_preview": "Roster preview",
        "roster_count": "participants",
        "no_questionnaires": "No question sets have been uploaded yet.",
        "no_rosters": "No rosters have been uploaded yet.",
        "wizard_validation": "Please classify every question.",
        "invalid_measurement_setup": "Check the measurement name, question set, roster, identifier and password.",
        "questionnaire": "Question set",
        "roster": "Roster",
        "measurement_name": "Measurement name",
        "user_identifier": "User identifier",
        "user_password": "User password",
        "save": "Save",
        "sociogram_indices": "Sociogram question indices (e.g. 1,3,5)",
        "go_to_user": "User interface",
        "instruction": "Please answer with exactly three teammates. Do not choose yourself!",
        "your_name": "Your name",
        "submit": "Submit",
        "results": "Results",
        "download_excel": "Download Excel",
        "download_pdf": "Download PDF",
        "sociogram": "Sociogram",
        "language": "Language",
        "theme": "Theme",
        "dark": "Dark",
        "light": "Light",
        "user_login": "User login",
        "identifier": "Identifier",
        "open_measurement": "Open questionnaire",
        "back_dashboard": "Back to dashboard",
        "tab_overview": "Overview",
        "tab_individual": "Individual report",
        "tab_team": "Team report",
        "tab_professional": "Professional report",
        "subgroups_title": "Exploratory relationship subgroups",
        "subgroups_description": "Groups are identified from the weighted, undirected projection of the sympathy-choice network. Clusters indicate network patterns; they do not prove friendship groups or fixed roles.",
        "team_network_map": "Team network map",
        "team_network_map_note": "Colors indicate the subgroups detected by the algorithm. Arrows show choice direction; edges show connections between subgroups.",
        "modularity": "Modularity (Q)",
        "subgroup": "subgroup",
        "members": "Members",
        "internal_weight": "Weighted internal ties",
        "internal_density": "Internal density",
        "between_groups": "Connections between subgroups",
        "weighted_connections": "weighted ties",
        "no_bridges": "No direct connections between the detected subgroups appear in the examined network.",
        "isolated_participants": "Participants with no ties in the sympathy network",
        "unclustered_participants": "Connected participants not assigned to a subgroup",
        "method": "Method",
        "exploratory_warning": "Clustering is exploratory and should be interpreted especially cautiously for small groups or incomplete measurements.",
        "no_network_for_groups": "There is no evaluable relationship network for subgroup detection.",
        "no_distinct_groups": "The network does not reliably separate into multiple meaningful subgroups. It appears to form one network or show only weak segmentation.",
        "groups_found": "The network shows multiple partially separated relationship subgroups. This is exploratory and requires additional information for professional interpretation.",
        "group_color": "Subgroup",
        "unclustered": "Unassigned",
        "isolates": "No ties",
        "one_way": "One-way choice",
        "mutual": "Mutual relationship",
        "no_sociogram": "No sympathy questions are selected, so a team network map cannot be created.",
        "community_method": "Weighted, undirected sympathy network; deterministic greedy modularity merging.",
        "overview_quick": "Quick overview",
        "submissions": "Submissions",
        "participants": "Participants",
        "sympathy_questions": "Sympathy questions",
        "functional_questions": "Functional questions",
        "overview_hint": "Choose a report tab for detailed analysis. Indicators are calculated from the selected measurement.",
        "aggregated_indicators": "Aggregated indicators",
        "no_calculable_network": "No calculable network is available.",
        "individual_report_title": "Individual athlete report",
        "individual_report_hint": "Select a participant. The tables show incoming choices and the athlete’s descriptive position in the sympathy network.",
        "select_athlete": "Select athlete",
        "individual_profile": "Individual relationship profile",
        "select_athlete_hint": "Select an athlete to view the detailed profile.",
        "incoming_voters": "Incoming nominators",
        "weighted_incoming": "Weighted incoming choices",
        "outgoing_targets": "Outgoing choices",
        "mutual_relationships": "Mutual relationships",
        "direct_network": "Direct relationship network",
        "direct_network_hint": "The map shows the selected athlete and teammates connected by at least one direct choice. Arrows indicate the direction of each choice.",
        "received_from": "Who selected this athlete?",
        "selected_by": "Who did this athlete select?",
        "mutual_contacts": "Mutual contacts",
        "data_interpretation": "Data-based interpretation notes",
        "profile_scope_note": "The profile describes choices appearing in the sympathy network.",
        "no_sympathy_question": "No sympathy question is selected, so an individual relationship network cannot be created.",
        "incoming_score_title": "Incoming choices and exploratory composite score",
        "incoming_score_hint": "Weighted values account for repeated choices across questions. The exploratory composite score is not a validated classical significance index.",
        "no_person_data": "No individual data is available.",
        "network_position": "Network position and centrality indicators",
        "network_position_hint": "Betweenness and closeness centrality are descriptive network measures, not psychological diagnoses or validated personality types.",
        "no_sympathy_network": "No sympathy network is selected.",
        "professional_interpretation": "Professional interpretation – sympathy network",
        "no_interpretation": "No sympathy question is selected, so no separate interpretation is available.",
        "network_roles": "Network roles and structural signals",
        "network_roles_hint": "The table describes the structure of the sympathy network. These signals may inform further professional inquiry, but do not by themselves support a diagnosis or personality-related conclusion.",
        "professional_considerations": "Suggested points for professional follow-up",
        "consideration_1": "Potential isolation signals should be checked through an individual conversation and further observation.",
        "consideration_2": "When interpreting subgroups and their connections, consider both on-field and off-field contexts.",
        "consideration_3": "An intermediary position does not necessarily indicate leadership; interpret it alongside the athlete’s own experience and team functioning.",
        "consideration_4": "Before any intervention, discuss the findings with the coaching staff and, where appropriate, the athletes.",
        "home_admin_description": "Admin: create question sets, rosters and measurements, and review sociograms and indicators.",
        "home_user_description": "User: complete a specific measurement by selecting three teammates.",
        "theme_toggle": "Toggle theme",
        "language_hu": "Hungarian",
        "language_en": "English",
        "no_choices": "No such choices appear in the examined network.",
        "no_network_data": "No network data is available.",
        "isolated_status": "Isolated in the examined network",
        "mutual_status": "Has at least one mutual tie",
        "connected_status": "Has ties, but no mutual tie is visible",
        "note_isolated": "No incoming or outgoing ties are visible in the examined sympathy network.",
        "note_no_incoming": "The athlete received no incoming sympathy choices in the examined questions; interpret this cautiously alongside other information.",
        "note_high_incoming": "The number of incoming nominators is more than one standard deviation above the group mean, indicating a relatively high number of social choices in this measurement.",
        "note_typical_incoming": "The number of incoming choices alone does not indicate an outstanding position within the group.",
        "note_mutual": "At least one mutual choice appears in the network.",
        "note_no_mutual": "No mutual choice appears in the aggregate of the selected questions.",
        "mutual_in_questions": "questions",
        "mutual_label": "mutual",
        "metric_low": "low",
        "metric_medium": "moderate",
        "metric_high": "high",
        "invalid_login": "Incorrect login details.",
        "invalid_user_login": "Incorrect user credentials.",
        "questionnaire_uploaded": "Questionnaire uploaded.",
        "roster_uploaded": "Roster uploaded.",
        "measurement_created": "Measurement created.",
        "measurement_status": "Status",
        "status_draft": "Draft",
        "status_active": "Active",
        "status_closed": "Closed",
        "status_archived": "Archived",
        "submitted_count": "Submitted",
        "missing_count": "Missing",
        "manage": "Manage",
        "change_status": "Save status",
        "duplicate_measurement": "Duplicate measurement",
        "new_measurement_name": "New measurement name",
        "new_user_identifier": "New user identifier",
        "new_user_password": "New user password",
        "duplicate_created": "A copy of the measurement was created as a draft.",
        "status_updated": "Measurement status updated.",
        "measurement_deleted": "The empty measurement was deleted.",
        "delete_empty_only": "Only measurements without responses can be deleted.",
        "delete_measurement": "Delete empty measurement",
        "confirm_delete": "Are you sure you want to delete this measurement? This cannot be undone.",
        "active_only": "This measurement is not currently active and cannot be completed.",
        "error_prefix": "Error",
        "already_submitted": "A submission has already been received for this name.",
        "submission_saved": "Submission saved successfully.",
        "at_least_four_names": "At least 4 names are required.",
        "empty_questionnaire": "The questionnaire file is empty.",
        "report_tabs_label": "Report tabs",
        "people": "people",
        "sociogram_legend": "Legend: grey = one-way, green = once mutual, orange = twice mutual, red = three or more mutual selections.",
        "functional_question_note": "This is a functional question, so no separate sociogram is shown.",
        "combined_sociogram": "Combined sociogram",
        "combined_sociogram_note": "The combined network of the selected sympathy questions.",
        "pdf_report_title": "Sociometry report",
        "pdf_sympathy_title": "Sympathy network indicators",
        "pdf_interpretation_title": "Brief interpretation",
        "pdf_sociogram_title": "Combined sociogram",
        "pdf_legend": "Legend: grey = one-way, green = once mutual, orange = twice mutual (double line), red = three or more mutual selections.",
        "pdf_no_sociogram": "No sympathy question is selected for the sociogram section of the PDF.",
        "self_choice_error": "You cannot select yourself.",
        "invalid_respondent": "The selected respondent is not on this measurement's roster.",
        "invalid_choice": "You can only select teammates listed in this measurement's roster.",
        "csrf_error": "The form security token is missing or expired. Reload the page and try again.",
        "exact_three_error": "Exactly 3 names must be selected.",
        "not_found": "Not found.",
        "participant_not_found": "Participant not found.",
        "no_sympathy_network_selected": "No sympathy network is selected.",
        "pdf_image_unavailable": "The sociogram image is unavailable in this runtime (matplotlib is missing).",
        "respondent": "Respondent", "submitted": "Submitted", "excel_summary": "Summary", "excel_responses": "Responses", "excel_name_summary": "Name summary", "excel_roles": "Network roles", "excel_question_breakdown": "Question breakdown",
    },
}

TABLE_LABELS = {
    "hu": {
        "name": "Név", "sym_in": "Rokonszenvi beérkező választók (egyedi)",
        "sym_weight": "Rokonszenvi beérkező választások (súlyozott)",
        "fun_in": "Funkcionális beérkező választók (egyedi)",
        "fun_weight": "Funkcionális beérkező választások (súlyozott)",
        "total_weight": "Összes súlyozott beérkező választás",
        "composite": "Kísérleti összetett pontszám (2×rokonszenv + funkció)",
        "interpretation": "Értelmezés", "raw_note": "Nyers hálózati érték; validált szerepkategória még nincs hozzárendelve",
        "incoming": "Beérkező kapcsolatok (egyedi)", "outgoing": "Kimenő kapcsolatok (egyedi)",
        "weighted_in": "Beérkező kapcsolatok (súlyozott)", "betweenness": "Közvetítői központiság (betweenness)",
        "closeness": "Kifelé irányuló közelségi központiság", "signals": "Strukturális jelzések",
        "network": "Hálózat", "density": "Hálózati sűrűség (egyedi irányított kapcsolatok / lehetséges kapcsolatok)",
        "reciprocal_pairs": "Kölcsönös párok száma", "mutual_person_ratio": "Kölcsönös kapcsolatban érintett személyek aránya",
        "mutual_per_person": "Kölcsönös párok száma / személyek száma", "cohesion": "Kölcsönös párok aránya az összes lehetséges párhoz képest",
        "vi_binary": "Viszonzottság (bináris)", "vi_weighted": "Viszonzottság (súlyozott, ismétlődő választásokkal)",
        "weighted_total": "Súlyozott beérkező választások összesen", "sym_sd": "Rokonszenvi választások szórása",
        "fun_sd": "Funkcionális választások szórása", "climate": "Csoportlégkör mutató", "isolates": "Izoláltak száma",
        "role_isolated": "Izolált", "role_mutual": "Kölcsönös kapcsolatok résztvevője",
        "role_high_in": "Átlag feletti beérkező kapcsolatszám", "role_bridge": "Közvetítői pozíció (útvonal-központiság)",
        "role_none": "Nincs kiemelt strukturális jelzés", "question_name": "Név", "question_total": "Összesen", "sympathy_network": "Rokonszenvi háló", "functional_network": "Funkcióháló", "full_network": "Teljes háló",
    },
    "en": {
        "name": "Name", "sym_in": "Incoming sympathy nominators (unique)",
        "sym_weight": "Incoming sympathy choices (weighted)", "fun_in": "Incoming functional nominators (unique)",
        "fun_weight": "Incoming functional choices (weighted)", "total_weight": "Total weighted incoming choices",
        "composite": "Exploratory composite score (2×sympathy + function)", "interpretation": "Interpretation",
        "raw_note": "Raw network value; no validated role category has been assigned",
        "incoming": "Incoming ties (unique)", "outgoing": "Outgoing ties (unique)",
        "weighted_in": "Incoming ties (weighted)", "betweenness": "Betweenness centrality", "closeness": "Outward closeness centrality", "signals": "Structural signals",
        "network": "Network", "density": "Network density (unique directed ties / possible ties)", "reciprocal_pairs": "Number of mutual dyads",
        "mutual_person_ratio": "Proportion of participants involved in mutual ties", "mutual_per_person": "Mutual dyads per participant",
        "cohesion": "Proportion of all possible dyads that are mutual", "vi_binary": "Reciprocity (binary)",
        "vi_weighted": "Reciprocity (weighted, including repeated choices)", "weighted_total": "Total weighted incoming choices",
        "sym_sd": "Dispersion of sympathy choices", "fun_sd": "Dispersion of functional choices", "climate": "Group climate indicator", "isolates": "Number of isolates",
        "role_isolated": "Isolated", "role_mutual": "Participant in mutual ties", "role_high_in": "Above-average incoming tie count",
        "role_bridge": "Intermediary position (path centrality)", "role_none": "No prominent structural signal", "question_name": "Name", "question_total": "Total",
        "sympathy_network": "Sympathy network", "functional_network": "Functional network", "full_network": "Combined network",
    },
}



def get_lang():
    lang = request.args.get("lang") or session.get("lang") or "hu"
    if lang not in TEXTS:
        lang = "hu"
    session["lang"] = lang
    return lang


def t(key):
    return TEXTS[get_lang()][key]


def switch_lang_url(to_lang: str):
    args = request.args.to_dict(flat=True)
    args["lang"] = to_lang
    endpoint = request.endpoint or "index"
    values = (request.view_args or {}).copy()
    return url_for(endpoint, **values, **args)


class PostgresConnection:
    """SQLite-kompatibilis SQL-kezelés PostgreSQL-kapcsolaton."""
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, params=()):
        cursor = self.connection.cursor(cursor_factory=DictCursor)
        cursor.execute(sql.replace("?", "%s"), params)
        return cursor

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()


def get_db():
    database_url = os.environ.get("DATABASE_URL", "").strip()

    # Helyi fejlesztés: SQLite
    if not database_url or database_url.startswith("sqlite:///"):
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn

    # Render: PostgreSQL
    if psycopg2 is None:
        raise RuntimeError("Hiányzik a psycopg2-binary csomag.")

    schema = os.environ.get("DB_SCHEMA", "sociometry").strip()

    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", schema):
        raise RuntimeError("Érvénytelen DB_SCHEMA érték.")

    database_url = database_url.replace("postgres://", "postgresql://", 1)

    connection = psycopg2.connect(
        database_url,
        cursor_factory=DictCursor
    )

    with connection.cursor() as cursor:
        cursor.execute(f'SET search_path TO "{schema}"')

    return PostgresConnection(connection)


def init_db():
    conn = get_db()

    if isinstance(conn, PostgresConnection):
        schema = os.environ.get("DB_SCHEMA", "sociometry").strip()

        with conn.connection.cursor() as cursor:
            cursor.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
            cursor.execute(f'SET search_path TO "{schema}"')

        statements = [
            "CREATE TABLE IF NOT EXISTS questionnaires (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, questions_json TEXT NOT NULL, created_at TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS rosters (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, names_json TEXT NOT NULL, created_at TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS measurements (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, questionnaire_id BIGINT NOT NULL, roster_id BIGINT NOT NULL, user_identifier TEXT NOT NULL, user_password_hash TEXT NOT NULL, created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active')",
            "CREATE TABLE IF NOT EXISTS measurement_questions (id BIGSERIAL PRIMARY KEY, measurement_id BIGINT NOT NULL, question_index INTEGER NOT NULL, question_text TEXT NOT NULL, include_sociogram INTEGER NOT NULL DEFAULT 0)",
            "CREATE TABLE IF NOT EXISTS responses (id BIGSERIAL PRIMARY KEY, measurement_id BIGINT NOT NULL, respondent_name TEXT NOT NULL, answers_json TEXT NOT NULL, created_at TEXT NOT NULL)",
            "ALTER TABLE measurements ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active'",
            "UPDATE measurements SET status='active' WHERE status IS NULL OR status=''",
        ]

        try:
            for statement in statements:
                conn.execute(statement)
            conn.commit()
        except Exception:
            conn.rollback()
            raise

        # A duplikációvédő index létrehozása nem akadályozhatja
        # az alkalmazás indulását.
        try:
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS ux_responses_measurement_respondent "
                "ON responses(measurement_id, respondent_name)"
            )
            conn.commit()
        except Exception:
            conn.rollback()
            import logging
            logging.exception(
            "Az egyedi válaszindex nem jött létre. "
            "Az alkalmazás tovább indul."
                )

    else:
        # Helyi SQLite-adatbázis
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS questionnaires (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                questions_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS rosters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                names_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS measurements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                questionnaire_id INTEGER NOT NULL,
                roster_id INTEGER NOT NULL,
                user_identifier TEXT NOT NULL,
                user_password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active'
            );

            CREATE TABLE IF NOT EXISTS measurement_questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                measurement_id INTEGER NOT NULL,
                question_index INTEGER NOT NULL,
                question_text TEXT NOT NULL,
                include_sociogram INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS responses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                measurement_id INTEGER NOT NULL,
                respondent_name TEXT NOT NULL,
                answers_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)

        measurement_columns = {
            row[1] for row in
            conn.execute("PRAGMA table_info(measurements)").fetchall()
        }

        if "status" not in measurement_columns:
            conn.execute(
                "ALTER TABLE measurements ADD COLUMN status TEXT NOT NULL DEFAULT 'active'"
            )

        conn.execute(
            "UPDATE measurements SET status='active' WHERE status IS NULL OR status=''"
        )
        conn.commit()

        try:
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS ux_responses_measurement_respondent "
                "ON responses(measurement_id, respondent_name)"
            )
            conn.commit()
        except sqlite3.IntegrityError:
            import logging
            logging.exception(
                "Duplicate response rows exist; unique response index was not created."
            )

    conn.close()


def admin_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("admin_authenticated"):
            return redirect(url_for("admin_login", lang=get_lang()))
        return func(*args, **kwargs)

    return wrapper


def parse_questionnaire_excel(file_storage):
    df = pd.read_excel(file_storage)
    first_col = df.columns[0]
    questions = [str(v).strip() for v in df[first_col].dropna().tolist() if str(v).strip()]
    if not questions:
        raise ValueError(t("empty_questionnaire"))
    return questions


def parse_roster_excel(file_storage):
    df = pd.read_excel(file_storage)
    first_col = df.columns[0]
    names = [str(v).strip() for v in df[first_col].dropna().tolist() if str(v).strip()]
    unique = []
    seen = set()
    for n in names:
        if n.lower() not in seen:
            unique.append(n)
            seen.add(n.lower())
    if len(unique) < 4:
        raise ValueError(t("at_least_four_names"))
    return unique


def load_measurement(measurement_id):
    conn = get_db()
    measurement = conn.execute("SELECT * FROM measurements WHERE id = ?", (measurement_id,)).fetchone()
    if not measurement:
        conn.close()
        return None, None, None, None
    questionnaire = conn.execute("SELECT * FROM questionnaires WHERE id = ?", (measurement["questionnaire_id"],)).fetchone()
    roster = conn.execute("SELECT * FROM rosters WHERE id = ?", (measurement["roster_id"],)).fetchone()
    mq = conn.execute(
        "SELECT question_index, question_text, include_sociogram FROM measurement_questions WHERE measurement_id = ? ORDER BY question_index",
        (measurement_id,),
    ).fetchall()
    conn.close()
    return measurement, questionnaire, roster, mq


def _safe_div(num, den):
    return num / den if den else 0.0


def _stddev(values):
    vals = list(values)
    if not vals:
        return 0.0
    mean = sum(vals) / len(vals)
    var = sum((v - mean) ** 2 for v in vals) / len(vals)
    return math.sqrt(var)


def _compute_layout(names, undirected_weights, reciprocal_levels):
    n = len(names)
    if n == 0:
        return {}
    if n == 1:
        return {names[0]: (0.0, 0.0)}

    positions = {}
    radius = 4.0
    for i, name in enumerate(names):
        angle = (2 * math.pi * i) / n
        positions[name] = [radius * math.cos(angle), radius * math.sin(angle)]

    step = 0.04
    min_dist = 0.001
    for _ in range(140):
        disp = {name: [0.0, 0.0] for name in names}

        for i, a in enumerate(names):
            xa, ya = positions[a]
            for b in names[i + 1 :]:
                xb, yb = positions[b]
                dx = xa - xb
                dy = ya - yb
                dist = math.sqrt(dx * dx + dy * dy) + min_dist
                force = 0.08 / dist
                fx = (dx / dist) * force
                fy = (dy / dist) * force
                disp[a][0] += fx
                disp[a][1] += fy
                disp[b][0] -= fx
                disp[b][1] -= fy

        for (a, b), w in undirected_weights.items():
            xa, ya = positions[a]
            xb, yb = positions[b]
            dx = xb - xa
            dy = yb - ya
            dist = math.sqrt(dx * dx + dy * dy) + min_dist
            target = max(0.8, 2.8 - min(w, 6) * 0.28)
            force = 0.05 * w * (dist - target)
            fx = (dx / dist) * force
            fy = (dy / dist) * force
            disp[a][0] += fx
            disp[a][1] += fy
            disp[b][0] -= fx
            disp[b][1] -= fy

        for name in names:
            positions[name][0] += disp[name][0] * step
            positions[name][1] += disp[name][1] * step

        cx = sum(positions[nm][0] for nm in names) / n
        cy = sum(positions[nm][1] for nm in names) / n
        for name in names:
            positions[name][0] -= cx
            positions[name][1] -= cy

        # Minimum távolság a többszörösen kölcsönös párok között
        for (a, b), level in reciprocal_levels.items():
            if level < 2:
                continue
            xa, ya = positions[a]
            xb, yb = positions[b]
            dx = xb - xa
            dy = yb - ya
            dist = math.sqrt(dx * dx + dy * dy) + min_dist
            min_required = 2.2 + (0.35 * min(level, 3))
            if dist < min_required:
                push = (min_required - dist) / 2
                ux = dx / dist
                uy = dy / dist
                positions[a][0] -= ux * push
                positions[a][1] -= uy * push
                positions[b][0] += ux * push
                positions[b][1] += uy * push

    return {k: tuple(v) for k, v in positions.items()}


def compute_metrics_for_questions(names, responses, question_indexes):
    """Build binary and weighted directed networks for the selected questions.

    Binary edges are used for classical indicators; edge weights count how many
    selected questions contain the same directed choice.
    """
    names = list(names)
    name_set = set(names)
    question_indexes = list(question_indexes)
    weighted_edges = {}  # (sender, target) -> number of selected questions
    edge_set_by_q = {q: set() for q in question_indexes}
    respondent_targets = {name: set() for name in names}

    for row in responses:
        sender = row["respondent_name"]
        if sender not in name_set:
            continue
        answers = json.loads(row["answers_json"])
        for q_idx in question_indexes:
            for target in answers.get(str(q_idx), []):
                if target not in name_set or sender == target:
                    continue
                edge = (sender, target)
                edge_set_by_q[q_idx].add(edge)
                weighted_edges[edge] = weighted_edges.get(edge, 0) + 1
                respondent_targets[sender].add(target)

    edge_set = set(weighted_edges)
    in_degree = {name: 0 for name in names}
    out_degree = {name: len(respondent_targets[name]) for name in names}
    weighted_in_degree = {name: 0 for name in names}
    weighted_out_degree = {name: 0 for name in names}
    for (sender, target), weight in weighted_edges.items():
        in_degree[target] += 1
        weighted_in_degree[target] += weight
        weighted_out_degree[sender] += weight

    reciprocal_pairs = 0
    reciprocal_levels = {}
    reciprocal_nodes = set()
    undirected_weights = {}
    weighted_mutual_total = 0
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            ab = weighted_edges.get((a, b), 0)
            ba = weighted_edges.get((b, a), 0)
            if ab or ba:
                undirected_weights[(a, b)] = ab + ba
            if ab and ba:
                reciprocal_pairs += 1
                reciprocal_nodes.update((a, b))
                reciprocal_levels[tuple(sorted((a, b)))] = sum(
                    1 for q in question_indexes
                    if (a, b) in edge_set_by_q[q] and (b, a) in edge_set_by_q[q]
                )
                weighted_mutual_total += min(ab, ba)

    n = len(names)
    possible_dyads = n * (n - 1) / 2
    directed_edge_count = len(edge_set)
    mutual_participant_ratio = _safe_div(len(reciprocal_nodes), n)
    mutual_dyads_per_person = _safe_div(reciprocal_pairs, n)
    cohesion_index = _safe_div(reciprocal_pairs, possible_dyads)
    binary_reciprocity = _safe_div(2 * reciprocal_pairs, directed_edge_count)
    weighted_reciprocity = _safe_div(2 * weighted_mutual_total, sum(weighted_edges.values()))

    # Question-level SDs are averaged to avoid letting a questionnaire with
    # more items dominate the group-climate ratio.
    sympathy_sds = []
    for q_idx in question_indexes:
        q_in = {name: 0 for name in names}
        for _, target in edge_set_by_q[q_idx]:
            q_in[target] += 1
        sympathy_sds.append(_stddev(q_in.values()))
    sd_sympathy = (sum(sympathy_sds) / len(sympathy_sds)) if sympathy_sds else 0.0
    sd_functional = _stddev(in_degree.values())
    group_climate = _safe_div(sd_sympathy, sd_functional) if sd_functional else None

    neighbors = {name: set() for name in names}
    for a, b in edge_set:
        neighbors[a].add(b)
        neighbors[b].add(a)
    triadic_edges = sum(
        1 for a, b in edge_set if (neighbors[a] & neighbors[b]) - {a, b}
    )
    density = _safe_div(directed_edge_count, n * (n - 1)) if n > 1 else 0.0
    isolates = sum(1 for name in names if in_degree[name] == 0 and out_degree[name] == 0)

    # Keep legacy keys temporarily so existing templates and exports continue
    # to work during the UI migration. CM is explicitly NOT the classical CM.
    return {
        "in_degree": in_degree,
        "out_degree": out_degree,
        "weighted_in_degree": weighted_in_degree,
        "weighted_out_degree": weighted_out_degree,
        "weighted_edges": weighted_edges,
        "edge_set": edge_set,
        "edge_set_by_q": edge_set_by_q,
        "reciprocal_pairs": reciprocal_pairs,
        "reciprocal_levels": reciprocal_levels,
        "reciprocal_nodes": reciprocal_nodes,
        "undirected_weights": undirected_weights,
        "isolates": isolates,
        "density": density,
        "reciprocity": binary_reciprocity,
        "k_ossz": directed_edge_count,
        "k_kolcs": reciprocal_pairs,
        "k_triad": triadic_edges,
        "classical": {
            "Koi_person_ratio": mutual_participant_ratio,
            "Si_mutual_dyads_per_person": mutual_dyads_per_person,
            "Koi_dyad_ratio": cohesion_index,
            "Vi_binary": binary_reciprocity,
            "Vi_weighted": weighted_reciprocity,
            "group_climate": group_climate,
            "sd_sympathy_mean_question": sd_sympathy,
            "sd_functional_binary": sd_functional,
        },
        # Legacy aliases: retained for backward compatibility, not endorsed
        # as canonical definitions.
        "KI": _safe_div(reciprocal_pairs, directed_edge_count),
        "VK": binary_reciprocity,
        "JI1": _safe_div(reciprocal_pairs, directed_edge_count),
        "JI2": _safe_div(triadic_edges, directed_edge_count),
        "SI": density,
        "KOH": cohesion_index,
        "CM": mutual_participant_ratio,
        "SD_rokonszenvi": sd_sympathy,
        "SD_funkcionalis": sd_functional,
        "Csoportlegkor": group_climate,
    }


def compute_metrics(names, responses, question_index):
    return compute_metrics_for_questions(names, responses, [question_index])


def compute_combined_metrics(names, responses, question_indexes):
    return compute_metrics_for_questions(names, responses, question_indexes)


def build_name_summary_rows(names, mq, sympathy_metrics, functional_metrics, lang="hu"):
    """Summarize incoming choices without assigning unvalidated role labels.

    Binary incoming degree counts distinct nominators; weighted incoming degree
    counts repeated choices across questions. The exploratory score is a
    transparent project-specific composite, not a validated sociometric index.
    """
    sympathy_in = sympathy_metrics["in_degree"] if sympathy_metrics else {n: 0 for n in names}
    functional_in = functional_metrics["in_degree"] if functional_metrics else {n: 0 for n in names}
    sympathy_weighted = sympathy_metrics["weighted_in_degree"] if sympathy_metrics else {n: 0 for n in names}
    functional_weighted = functional_metrics["weighted_in_degree"] if functional_metrics else {n: 0 for n in names}

    rows = []
    for name in names:
        sym_binary = sympathy_in.get(name, 0)
        fun_binary = functional_in.get(name, 0)
        sym_weight = sympathy_weighted.get(name, 0)
        fun_weight = functional_weighted.get(name, 0)
        labels = TABLE_LABELS[lang]
        rows.append({
            labels["name"]: name,
            labels["sym_in"]: sym_binary,
            labels["sym_weight"]: sym_weight,
            labels["fun_in"]: fun_binary,
            labels["fun_weight"]: fun_weight,
            labels["total_weight"]: sym_weight + fun_weight,
            labels["composite"]: 2 * sym_weight + fun_weight,
            labels["interpretation"]: labels["raw_note"],
        })
    return rows



def compute_network_role_rows(names, metrics, lang="hu"):
    """Return descriptive structural positions for a directed choice network.

    Betweenness uses unweighted shortest paths on the binary graph. Closeness
    is outward (how readily a person can reach others through choices).
    Labels are descriptive flags, not validated sociometric role categories.
    """
    names = list(names)
    n = len(names)
    edges = metrics.get("edge_set", set())
    adjacency = {name: [] for name in names}
    for source, target in edges:
        if source in adjacency and target in adjacency:
            adjacency[source].append(target)

    # Brandes' exact unweighted directed betweenness centrality.
    betweenness = {name: 0.0 for name in names}
    closeness = {name: 0.0 for name in names}
    for source in names:
        stack = []
        predecessors = {v: [] for v in names}
        sigma = {v: 0.0 for v in names}
        distance = {v: -1 for v in names}
        sigma[source] = 1.0
        distance[source] = 0
        queue = [source]
        for vertex in queue:
            stack.append(vertex)
            for neighbor in adjacency[vertex]:
                if distance[neighbor] < 0:
                    queue.append(neighbor)
                    distance[neighbor] = distance[vertex] + 1
                if distance[neighbor] == distance[vertex] + 1:
                    sigma[neighbor] += sigma[vertex]
                    predecessors[neighbor].append(vertex)
        reachable = [d for v, d in distance.items() if v != source and d > 0]
        if reachable:
            reach_count = len(reachable)
            total_distance = sum(reachable)
            closeness[source] = (reach_count / total_distance) * (reach_count / (n - 1)) if n > 1 else 0.0
        dependency = {v: 0.0 for v in names}
        while stack:
            target = stack.pop()
            for predecessor in predecessors[target]:
                if sigma[target]:
                    dependency[predecessor] += (sigma[predecessor] / sigma[target]) * (1 + dependency[target])
            if target != source:
                betweenness[target] += dependency[target]
    if n > 2:
        scale = 1 / ((n - 1) * (n - 2))
        betweenness = {name: value * scale for name, value in betweenness.items()}

    indegree = metrics.get("in_degree", {})
    outdegree = metrics.get("out_degree", {})
    weighted_in = metrics.get("weighted_in_degree", {})
    mutual_nodes = metrics.get("reciprocal_nodes", set())
    values = [indegree.get(name, 0) for name in names]
    mean_in = (sum(values) / n) if n else 0.0
    sd_in = _stddev(values)
    rows = []
    for name in names:
        incoming = indegree.get(name, 0)
        outgoing = outdegree.get(name, 0)
        roles = []
        if incoming == 0 and outgoing == 0:
            roles.append(TABLE_LABELS[lang]["role_isolated"])
        if name in mutual_nodes:
            roles.append(TABLE_LABELS[lang]["role_mutual"])
        if sd_in > 0 and incoming > mean_in + sd_in:
            roles.append(TABLE_LABELS[lang]["role_high_in"])
        if betweenness[name] > 0:
            roles.append(TABLE_LABELS[lang]["role_bridge"])
        if not roles:
            roles.append(TABLE_LABELS[lang]["role_none"])
        labels = TABLE_LABELS[lang]
        rows.append({
            labels["name"]: name,
            labels["incoming"]: incoming,
            labels["outgoing"]: outgoing,
            labels["weighted_in"]: weighted_in.get(name, 0),
            labels["betweenness"]: round(betweenness[name], 4),
            labels["closeness"]: round(closeness[name], 4),
            labels["signals"]: "; ".join(roles),
        })
    return rows

def build_individual_profiles(names, metrics, lang="hu"):
    """Create factual, non-diagnostic individual summaries from the sympathy graph."""
    names = list(names)
    edges = metrics.get("edge_set", set())
    weighted = metrics.get("weighted_edges", {})
    mutual_nodes = metrics.get("reciprocal_nodes", set())
    indegree = metrics.get("in_degree", {})
    outdegree = metrics.get("out_degree", {})
    mean_in = (sum(indegree.values()) / len(names)) if names else 0.0
    sd_in = _stddev(indegree.values()) if names else 0.0
    profiles = {}
    for name in names:
        incoming = sorted(source for source, target in edges if target == name)
        outgoing = sorted(target for source, target in edges if source == name)
        mutual = sorted(other for other in names if (name, other) in edges and (other, name) in edges)
        notes = []
        if not incoming and not outgoing:
            notes.append(TEXTS[lang]["note_isolated"])
        elif not incoming:
            notes.append(TEXTS[lang]["note_no_incoming"])
        elif sd_in > 0 and indegree.get(name, 0) > mean_in + sd_in:
            notes.append(TEXTS[lang]["note_high_incoming"])
        else:
            notes.append(TEXTS[lang]["note_typical_incoming"])
        if mutual:
            notes.append(TEXTS[lang]["note_mutual"])
        else:
            notes.append(TEXTS[lang]["note_no_mutual"])
        profiles[name] = {
            "incoming_count": indegree.get(name, 0),
            "incoming_weight": metrics.get("weighted_in_degree", {}).get(name, 0),
            "outgoing_count": outdegree.get(name, 0),
            "outgoing_weight": metrics.get("weighted_out_degree", {}).get(name, 0),
            "incoming_names": incoming,
            "outgoing_names": outgoing,
            "mutual_names": mutual,
            "incoming_weights": {person: weighted.get((person, name), 0) for person in incoming},
            "outgoing_weights": {person: weighted.get((name, person), 0) for person in outgoing},
            "mutual_levels": {person: metrics.get("reciprocal_levels", {}).get(tuple(sorted((name, person))), 0) for person in mutual},
            "notes": notes,
            "network_status": TEXTS[lang]["isolated_status"] if not incoming and not outgoing else (TEXTS[lang]["mutual_status"] if mutual else TEXTS[lang]["connected_status"]),
        }
    return profiles



def detect_communities(names, metrics):
    """Deterministic weighted modularity clustering for an undirected projection.

    This is an exploratory structural aid, not a validated sociometric role
    classification. It uses the combined sympathy graph and preserves isolates.
    """
    names = list(names)
    raw_weights = metrics.get("undirected_weights", {})
    weights = {}
    for (a, b), weight in raw_weights.items():
        if a in names and b in names and a != b and weight > 0:
            key = tuple(sorted((a, b)))
            weights[key] = weights.get(key, 0.0) + float(weight)

    degree = {name: 0.0 for name in names}
    for (a, b), weight in weights.items():
        degree[a] += weight
        degree[b] += weight
    total_weight = sum(weights.values())
    isolates = sorted(name for name in names if degree[name] == 0)
    empty_result = {
        "status_key": "no_network_for_groups",
        "status": "Nincs értékelhető kapcsolati háló az alcsoportok feltárásához.",
        "modularity": None,
        "groups": [],
        "bridges": [],
        "isolates": isolates,
        "unclustered": [],
        "method": "Súlyozott, irányítatlan rokonszenvi háló; determinisztikus greedy modularity összevonás.",
    }
    if len(names) < 3 or total_weight <= 0:
        return empty_result

    # Community membership is represented as sets; cross-community edge
    # weights are updated after each greedy merge.
    communities = {i: {name} for i, name in enumerate(names)}
    node_community = {name: i for i, name in enumerate(names)}
    cross = {}
    for (a, b), weight in weights.items():
        ca, cb = node_community[a], node_community[b]
        key = tuple(sorted((ca, cb)))
        cross[key] = cross.get(key, 0.0) + weight
    community_degree = {i: degree[name] for i, name in enumerate(names)}

    def modularity(partition):
        q = 0.0
        for members in partition.values():
            internal = sum(
                weight for (a, b), weight in weights.items()
                if a in members and b in members
            )
            degree_sum = sum(degree[name] for name in members)
            q += internal / total_weight - (degree_sum / (2 * total_weight)) ** 2
        return q

    best_partition = {key: set(value) for key, value in communities.items()}
    best_q = modularity(best_partition)
    next_id = len(names)
    while len(communities) > 1:
        candidates = []
        for (ca, cb), edge_weight in cross.items():
            if ca not in communities or cb not in communities:
                continue
            gain = edge_weight / total_weight - (
                community_degree[ca] * community_degree[cb]
            ) / (2 * total_weight * total_weight)
            candidates.append((gain, ca, cb))
        if not candidates:
            break
        gain, ca, cb = max(candidates, key=lambda item: (item[0], -item[1], -item[2]))
        if gain <= 0:
            break

        merged_members = communities.pop(ca) | communities.pop(cb)
        merged_degree = community_degree.pop(ca) + community_degree.pop(cb)
        communities[next_id] = merged_members
        community_degree[next_id] = merged_degree

        updated_cross = {}
        for (x, y), value in cross.items():
            if x in (ca, cb) and y in (ca, cb):
                continue
            nx = next_id if x in (ca, cb) else x
            ny = next_id if y in (ca, cb) else y
            if nx == ny:
                continue
            key = tuple(sorted((nx, ny)))
            updated_cross[key] = updated_cross.get(key, 0.0) + value
        cross = updated_cross
        q = modularity(communities)
        if q > best_q + 1e-12:
            best_q = q
            best_partition = {key: set(value) for key, value in communities.items()}
        next_id += 1

    clusters = [sorted(members) for members in best_partition.values() if len(members) >= 2]
    clusters.sort(key=lambda members: (-len(members), members[0]))
    if len(clusters) < 2 or best_q < 0.05:
        return {
            **empty_result,
            "status_key": "no_distinct_groups",
            "status": "A hálózat alapján nem különül el megbízhatóan több, értelmezhető alcsoport. A kapcsolatok inkább egyetlen hálózatot vagy gyenge tagolódást mutatnak.",
            "modularity": round(best_q, 4),
        }

    membership = {}
    group_rows = []
    for index, members in enumerate(clusters, start=1):
        group_id = f"A{index}"
        for name in members:
            membership[name] = group_id
        internal_weight = sum(
            weight for (a, b), weight in weights.items()
            if a in members and b in members
        )
        possible = len(members) * (len(members) - 1) / 2
        group_rows.append({
            "id": group_id,
            "members": members,
            "size": len(members),
            "internal_weight": round(internal_weight, 2),
            "internal_density": round(internal_weight / possible, 3) if possible else 0,
        })

    unclustered = sorted(name for name in names if name not in membership and name not in isolates)
    bridge_totals = {}
    for (a, b), weight in weights.items():
        ga, gb = membership.get(a), membership.get(b)
        if ga and gb and ga != gb:
            key = tuple(sorted((ga, gb)))
            bridge_totals[key] = bridge_totals.get(key, 0.0) + weight
    bridges = [
        {"groups": f"{a}–{b}", "weight": round(weight, 2)}
        for (a, b), weight in sorted(bridge_totals.items(), key=lambda item: (-item[1], item[0]))
    ]
    return {
        "status_key": "groups_found",
        "status": "A hálózatban több, egymástól részben elkülönülő kapcsolati alcsoport rajzolódik ki. Az eredmény feltáró jellegű, és a szakmai értelmezéshez további információ szükséges.",
        "modularity": round(best_q, 4),
        "groups": group_rows,
        "bridges": bridges,
        "membership": membership,
        "isolates": isolates,
        "unclustered": unclustered,
        "method": "Súlyozott, irányítatlan rokonszenvi háló; determinisztikus greedy modularity összevonás.",
    }


def build_name_question_breakdown(names, responses, mq, lang="hu"):
    rows = []
    per_question_metrics = {item["question_index"]: compute_metrics(names, responses, item["question_index"]) for item in mq}
    for name in names:
        row = {TABLE_LABELS[lang]["question_name"]: name}
        total = 0
        for item in mq:
            val = per_question_metrics[item["question_index"]]["in_degree"].get(name, 0)
            row[f"Q{item['question_index'] + 1}"] = val
            total += val
        row[TABLE_LABELS[lang]["question_total"]] = total
        rows.append(row)
    return rows


def metrics_row(label, metrics, lang="hu"):
    classical = metrics["classical"]
    labels = TABLE_LABELS[lang]
    return {
        labels["network"]: label,
        labels["density"]: round(metrics["density"], 4),
        labels["reciprocal_pairs"]: metrics["reciprocal_pairs"],
        labels["mutual_person_ratio"]: round(classical["Koi_person_ratio"], 4),
        labels["mutual_per_person"]: round(classical["Si_mutual_dyads_per_person"], 4),
        labels["cohesion"]: round(classical["Koi_dyad_ratio"], 4),
        labels["vi_binary"]: round(classical["Vi_binary"], 4),
        labels["vi_weighted"]: round(classical["Vi_weighted"], 4),
        labels["weighted_total"]: sum(metrics["weighted_in_degree"].values()),
        labels["sym_sd"]: round(metrics["SD_rokonszenvi"], 4),
        labels["fun_sd"]: round(metrics["SD_funkcionalis"], 4),
        labels["climate"]: round(classical["group_climate"], 4) if classical["group_climate"] is not None else None,
        labels["isolates"]: metrics["isolates"],
    }


def _metric_level(value, low, high, lang="hu"):
    if value < low:
        return TEXTS[lang]["metric_low"]
    if value < high:
        return TEXTS[lang]["metric_medium"]
    return TEXTS[lang]["metric_high"]


def build_metric_interpretations(metrics, lang="hu"):
    return [
        {
            "name": "Kölcsönösségi index (KI)" if lang == "hu" else "Reciprocity index (KI)",
            "value": round(metrics["KI"], 4),
            "text": (f"A kölcsönösség {_metric_level(metrics['KI'], 0.2, 0.5, lang)} szintű." if lang == "hu" else f"Reciprocity is {_metric_level(metrics['KI'], 0.2, 0.5, lang)}."),
        },
        {
            "name": "Sűrűségi index (SI)" if lang == "hu" else "Density index (SI)",
            "value": round(metrics["SI"], 4),
            "text": (f"A háló telítettsége {_metric_level(metrics['SI'], 0.25, 0.55, lang)}." if lang == "hu" else f"Network density is {_metric_level(metrics['SI'], 0.25, 0.55, lang)}."),
        },
        {
            "name": "Kohéziós index (KOH)" if lang == "hu" else "Cohesion index (KOH)",
            "value": round(metrics["KOH"], 4),
            "text": (f"A csoport kohéziója {_metric_level(metrics['KOH'], 0.2, 0.45, lang)}." if lang == "hu" else f"Group cohesion is {_metric_level(metrics['KOH'], 0.2, 0.45, lang)}."),
        },
        {
            "name": "Kölcsönös kapcsolatokban érintett személyek aránya (nem klasszikus CM)" if lang == "hu" else "Participants involved in mutual ties (not classical CM)",
            "value": round(metrics["CM"], 4),
            "text": ("Azon résztvevők aránya, akik legalább egy kölcsönös kapcsolatban szerepelnek; ez nem a klasszikus centrális–marginális mutató." if lang == "hu" else "The proportion of participants involved in at least one mutual tie; this is not the classical central–marginal measure."),
        },
    ]


def draw_sociogram(names, metrics, title, node_groups=None, lang="hu"):
    if not names:
        return None
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.lines import Line2D
    except Exception as exc:
        raise RuntimeError("Matplotlib is required for sociogram rendering") from exc

    edge_set = metrics["edge_set"]
    reciprocal_levels = metrics.get("reciprocal_levels", {})
    positions = _compute_layout(names, metrics.get("undirected_weights", {}), reciprocal_levels)

    fig, ax = plt.subplots(figsize=(9, 7))
    mutual_color_map = {1: "#22c55e", 2: "#f59e0b", 3: "#ef4444"}

    for a, b in sorted(edge_set):
        x1, y1 = positions[a]
        x2, y2 = positions[b]
        mutual = (b, a) in edge_set

        if mutual:
            level = min(
                reciprocal_levels.get((a, b), reciprocal_levels.get((b, a), 1)),
                3
            )
            color = mutual_color_map[level]
            rad_base = 0.16 if a < b else -0.16
            lw = 1.7 + (0.4 * level)

            if level == 2:
                # Kétszeres kölcsönösségnél dupla vonal fekete-fehér nyomtatáshoz is jól látható
                for extra in (0.06, -0.06):
                    ax.annotate(
                        "",
                        xy=(x2, y2),
                        xytext=(x1, y1),
                        arrowprops=dict(
                            arrowstyle="->",
                            color=color,
                            lw=2.0,
                            alpha=0.95,
                            shrinkA=20,
                            shrinkB=20,
                            connectionstyle=f"arc3,rad={rad_base + extra}",
                        ),
                    )
                continue
            rad = rad_base
        else:
            color = "#64748b"
            rad = 0.0
            lw = 1.4

        ax.annotate(
            "",
            xy=(x2, y2),
            xytext=(x1, y1),
            arrowprops=dict(
                arrowstyle="->",
                color=color,
                lw=lw,
                alpha=0.9,
                shrinkA=20,
                shrinkB=20,
                connectionstyle=f"arc3,rad={rad}",
            ),
        )

    in_degree = metrics.get("in_degree", {})
    max_in = max(in_degree.values()) if in_degree else 1
    palette = ["#60a5fa", "#f59e0b", "#34d399", "#c084fc", "#fb7185", "#2dd4bf", "#a3a3a3", "#facc15"]
    group_ids = sorted({value for value in (node_groups or {}).values() if value})
    group_colors = {group_id: palette[i % len(palette)] for i, group_id in enumerate(group_ids)}
    for name in names:
        x, y = positions[name]
        strength = in_degree.get(name, 0) / max(max_in, 1)
        if node_groups is not None:
            node_color = group_colors.get(node_groups.get(name), "#cbd5e1")
        else:
            node_color = (1.0, 0.95 - 0.45 * strength, 0.65 - 0.45 * strength)
        ax.scatter([x], [y], s=1200, color=node_color, edgecolors="#111827", linewidths=1.6, zorder=3)
        ax.text(x, y + 0.18, name, ha="center", va="center", color="#111827", fontsize=9, fontweight="bold", zorder=4)

    if node_groups is not None:
        group_label = "Alcsoport" if lang == "hu" else "Subgroup"
        unassigned_label = "Nem besorolt" if lang == "hu" else "Unassigned"
        legend_items = [Line2D([0], [0], marker="o", color="w", markerfacecolor=group_colors[group_id], markeredgecolor="#111827", markersize=10, label=f"{group_label} {group_id}") for group_id in group_ids]
        if any(name not in (node_groups or {}) for name in names):
            legend_items.append(Line2D([0], [0], marker="o", color="w", markerfacecolor="#cbd5e1", markeredgecolor="#111827", markersize=10, label=unassigned_label))
        edge_labels = (["Egyirányú választás", "1× kölcsönös", "2× kölcsönös", "3×+ kölcsönös"] if lang == "hu" else ["One-way choice", "1× mutual", "2× mutual", "3×+ mutual"])
        legend_items.extend([
            Line2D([0], [0], color="#64748b", lw=1.6, label=edge_labels[0]),
            Line2D([0], [0], color=mutual_color_map[1], lw=2.0, label=edge_labels[1]),
            Line2D([0], [0], color=mutual_color_map[2], lw=2.4, label=edge_labels[2]),
            Line2D([0], [0], color=mutual_color_map[3], lw=2.8, label=edge_labels[3]),
        ])
        ax.legend(handles=legend_items, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=min(4, max(1, len(legend_items))), frameon=True)
    else:
        if lang == "hu":
            labels = ["Egyirányú választás", "1× kölcsönös", "2× kölcsönös (dupla vonal)", "3×+ kölcsönös"]
        else:
            labels = ["One-way choice", "1× mutual", "2× mutual (double line)", "3×+ mutual"]
        legend_items = [
            Line2D([0], [0], color="#64748b", lw=1.6, label=labels[0]),
            Line2D([0], [0], color=mutual_color_map[1], lw=2.0, label=labels[1]),
            Line2D([0], [0], color=mutual_color_map[2], lw=2.0, label=labels[2]),
            Line2D([0], [0], color=mutual_color_map[3], lw=2.8, label=labels[3]),
        ]
        ax.legend(handles=legend_items, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=2, frameon=True)

    ax.set_title(title)
    ax.axis("off")
    ax.margins(0.2)
    buf = io.BytesIO()
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(buf, format="png", dpi=150)
    plt.close(fig)
    buf.seek(0)
    return buf


@app.context_processor
def inject_common():
    return {
        "lang": get_lang(),
        "texts": TEXTS[get_lang()],
        "switch_lang_url": switch_lang_url,
        "csrf_token": get_csrf_token(),
    }


@app.get("/")
def index():
    return render_template("index.html")


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        email = request.form.get("email", "").lower().strip()
        password = request.form.get("password", "")
        if ADMIN_PASSWORD_HASH and email == ADMIN_EMAIL and check_password_hash(ADMIN_PASSWORD_HASH, password):
            current_lang = get_lang()
            session.clear()
            session["lang"] = current_lang
            session["csrf_token"] = secrets.token_urlsafe(32)
            session["admin_authenticated"] = True
            return redirect(url_for("admin_dashboard", lang=current_lang))
        flash(t("invalid_login"), "error")
    return render_template("admin_login.html")


@app.get("/admin/logout")
def admin_logout():
    session.pop("admin_authenticated", None)
    return redirect(url_for("index", lang=get_lang()))


@app.route("/admin", methods=["GET", "POST"])
@admin_required
def admin_dashboard():
    conn = get_db()
    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "upload_questionnaire":
                name = request.form.get("name", "").strip()
                file = request.files.get("file")
                questions = parse_questionnaire_excel(file)
                conn.execute(
                    "INSERT INTO questionnaires(name, questions_json, created_at) VALUES(?,?,?)",
                    (name, json.dumps(questions, ensure_ascii=False), datetime.utcnow().isoformat()),
                )
                conn.commit()
                flash(t("questionnaire_uploaded"), "success")
            elif action == "upload_roster":
                name = request.form.get("name", "").strip()
                file = request.files.get("file")
                names = parse_roster_excel(file)
                conn.execute(
                    "INSERT INTO rosters(name, names_json, created_at) VALUES(?,?,?)",
                    (name, json.dumps(names, ensure_ascii=False), datetime.utcnow().isoformat()),
                )
                conn.commit()
                flash(t("roster_uploaded"), "success")
            elif action == "update_measurement_status":
                measurement_id = int(request.form.get("measurement_id", ""))
                status = request.form.get("status", "")
                if status not in {"draft", "active", "closed", "archived"}:
                    raise ValueError(t("invalid_measurement_setup"))
                exists = conn.execute("SELECT id FROM measurements WHERE id=?", (measurement_id,)).fetchone()
                if not exists:
                    raise ValueError(t("not_found"))
                conn.execute("UPDATE measurements SET status=? WHERE id=?", (status, measurement_id))
                conn.commit()
                flash(t("status_updated"), "success")
            elif action == "duplicate_measurement":
                measurement_id = int(request.form.get("measurement_id", ""))
                new_name = request.form.get("new_measurement_name", "").strip()
                new_identifier = request.form.get("new_user_identifier", "").strip()
                new_password = request.form.get("new_user_password", "")
                source = conn.execute("SELECT * FROM measurements WHERE id=?", (measurement_id,)).fetchone()
                if not source or not new_name or not new_identifier or len(new_password) < 8:
                    raise ValueError(t("invalid_measurement_setup"))
                conn.execute("BEGIN")
                cur = conn.execute(
                    "INSERT INTO measurements(name, questionnaire_id, roster_id, user_identifier, user_password_hash, created_at, status) VALUES(?,?,?,?,?,?, 'draft') RETURNING id",
                    (new_name, source["questionnaire_id"], source["roster_id"], new_identifier,
                     generate_password_hash(new_password), datetime.utcnow().isoformat()),
                )
                new_id = cur.fetchone()["id"]
                conn.execute(
                    "INSERT INTO measurement_questions(measurement_id, question_index, question_text, include_sociogram) "
                    "SELECT ?, question_index, question_text, include_sociogram FROM measurement_questions WHERE measurement_id=?",
                    (new_id, measurement_id),
                )
                conn.commit()
                flash(t("duplicate_created"), "success")
            elif action == "delete_measurement":
                measurement_id = int(request.form.get("measurement_id", ""))
                measurement_to_delete = conn.execute("SELECT status FROM measurements WHERE id=?", (measurement_id,)).fetchone()
                response_count = conn.execute("SELECT COUNT(*) FROM responses WHERE measurement_id=?", (measurement_id,)).fetchone()[0]
                if not measurement_to_delete or measurement_to_delete["status"] != "draft" or response_count:
                    raise ValueError(t("delete_empty_only"))
                conn.execute("DELETE FROM measurement_questions WHERE measurement_id=?", (measurement_id,))
                deleted = conn.execute("DELETE FROM measurements WHERE id=?", (measurement_id,)).rowcount
                if not deleted:
                    raise ValueError(t("not_found"))
                conn.commit()
                flash(t("measurement_deleted"), "success")
            elif action == "create_measurement":
                m_name = request.form.get("measurement_name", "").strip()
                identifier = request.form.get("user_identifier", "").strip()
                password = request.form.get("user_password", "")
                try:
                    questionnaire_id = int(request.form.get("questionnaire_id", ""))
                    roster_id = int(request.form.get("roster_id", ""))
                except (TypeError, ValueError):
                    raise ValueError(t("invalid_measurement_setup"))

                q = conn.execute("SELECT * FROM questionnaires WHERE id=?", (questionnaire_id,)).fetchone()
                r = conn.execute("SELECT * FROM rosters WHERE id=?", (roster_id,)).fetchone()
                if not m_name or not identifier or not password or not q or not r:
                    raise ValueError(t("invalid_measurement_setup"))
                questions = json.loads(q["questions_json"])
                if not isinstance(questions, list) or not questions:
                    raise ValueError(t("empty_questionnaire"))

                classifications = []
                for idx in range(len(questions)):
                    question_type = request.form.get(f"question_type_{idx}", "")
                    if question_type not in {"sympathy", "functional"}:
                        raise ValueError(t("wizard_validation"))
                    classifications.append(question_type)

                status = request.form.get("measurement_status", "active")
                if status not in {"draft", "active"}:
                    raise ValueError(t("invalid_measurement_setup"))
                conn.execute("BEGIN")
                cur = conn.execute(
                    "INSERT INTO measurements(name, questionnaire_id, roster_id, user_identifier, user_password_hash, created_at, status) VALUES(?,?,?,?,?,?,?) RETURNING id",
                    (m_name, questionnaire_id, roster_id, identifier,
                     generate_password_hash(password), datetime.utcnow().isoformat(), status),
                )
                measurement_id = cur.fetchone()["id"]
                for idx, question in enumerate(questions):
                    include_sociogram = 1 if classifications[idx] == "sympathy" else 0
                    conn.execute(
                        "INSERT INTO measurement_questions(measurement_id, question_index, question_text, include_sociogram) VALUES(?,?,?,?)",
                        (measurement_id, idx, question, include_sociogram),
                    )
                conn.commit()
                flash(t("measurement_created"), "success")
        except Exception as exc:
            conn.rollback()
            flash(f"{t('error_prefix')}: {exc}", "error")

    questionnaires = conn.execute("SELECT * FROM questionnaires ORDER BY id DESC").fetchall()
    rosters = conn.execute("SELECT * FROM rosters ORDER BY id DESC").fetchall()
    measurements = conn.execute(
        "SELECT m.*, (SELECT COUNT(*) FROM responses r WHERE r.measurement_id=m.id) AS submitted_count, "
        "(SELECT COUNT(*) FROM rosters ro WHERE ro.id=m.roster_id) AS roster_exists "
        "FROM measurements m ORDER BY m.id DESC"
    ).fetchall()
    measurement_rows = []
    for measurement_row in measurements:
        roster_row = conn.execute("SELECT names_json FROM rosters WHERE id=?", (measurement_row["roster_id"],)).fetchone()
        roster_size = len(json.loads(roster_row["names_json"])) if roster_row else 0
        item = dict(measurement_row)
        item["roster_size"] = roster_size
        item["missing_count"] = max(0, roster_size - item["submitted_count"])
        measurement_rows.append(item)
    measurements = measurement_rows
    questionnaire_data = [
        {"id": row["id"], "name": row["name"], "questions": json.loads(row["questions_json"])}
        for row in questionnaires
    ]
    roster_data = [
        {"id": row["id"], "name": row["name"], "names": json.loads(row["names_json"])}
        for row in rosters
    ]
    conn.close()
    return render_template(
        "admin_dashboard.html",
        questionnaires=questionnaires,
        rosters=rosters,
        measurements=measurements,
        questionnaire_data=questionnaire_data,
        roster_data=roster_data,
    )


@app.route("/user/login", methods=["GET", "POST"])
def user_login():
    if request.method == "POST":
        try:
            measurement_id = int(request.form.get("measurement_id", ""))
        except (TypeError, ValueError):
            measurement_id = -1
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        conn = get_db()
        m = conn.execute("SELECT * FROM measurements WHERE id = ?", (measurement_id,)).fetchone()
        conn.close()
        if m and m["status"] == "active" and m["user_identifier"] == identifier and check_password_hash(m["user_password_hash"], password):
            current_lang = get_lang()
            session.clear()
            session["lang"] = current_lang
            session["csrf_token"] = secrets.token_urlsafe(32)
            session["user_measurement_id"] = measurement_id
            return redirect(url_for("user_questionnaire", lang=current_lang))
        flash(t("invalid_user_login"), "error")

    conn = get_db()
    measurements = conn.execute("SELECT id, name FROM measurements WHERE status='active' ORDER BY id DESC").fetchall()
    conn.close()
    return render_template("user_login.html", measurements=measurements)


@app.get("/user/logout")
def user_logout():
    current_lang = get_lang()
    session.pop("user_measurement_id", None)
    session.pop("csrf_token", None)
    session["lang"] = current_lang
    return redirect(url_for("index", lang=current_lang))


@app.route("/user/questionnaire", methods=["GET", "POST"])
def user_questionnaire():
    measurement_id = session.get("user_measurement_id")
    if not measurement_id:
        return redirect(url_for("user_login", lang=get_lang()))

    measurement, _, roster, mq = load_measurement(measurement_id)
    if not measurement or not roster:
        session.pop("user_measurement_id", None)
        return redirect(url_for("user_login", lang=get_lang()))
    if measurement["status"] != "active":
        session.pop("user_measurement_id", None)
        flash(t("active_only"), "error")
        return redirect(url_for("user_login", lang=get_lang()))
    names = json.loads(roster["names_json"])

    selected_answers = {}
    selected_respondent = ""

    if request.method == "POST":
        respondent = request.form.get("respondent_name")
        selected_respondent = respondent or ""
        answers = {}
        errors = []

        if respondent not in names:
            errors.append(t("invalid_respondent"))

        for item in mq:
            key = str(item["question_index"])
            selected = request.form.getlist(f"q_{item['question_index']}")
            unique_selected = list(dict.fromkeys(selected))
            selected_answers[key] = unique_selected
            if respondent in unique_selected:
                errors.append(t("self_choice_error"))
            if any(name not in names for name in unique_selected):
                errors.append(t("invalid_choice"))
            if len(unique_selected) != 3:
                errors.append(t("exact_three_error"))
            answers[key] = unique_selected

        if errors:
            for e in set(errors):
                flash(e, "error")
        else:
            conn = get_db()

            try:
                 # Adatbázis-zárolás az ellenőrzés és a mentés idejére.
                if isinstance(conn, PostgresConnection):
                    conn.execute(
                            "SELECT pg_advisory_xact_lock(hashtext(?), hashtext(?))",
                            (str(measurement_id), respondent),
                        )
                else:
                        conn.execute("BEGIN IMMEDIATE")

                    # Ellenőrizzük, hogy érkezett-e már válasz.
                already = conn.execute(
                        "SELECT id FROM responses "
                        "WHERE measurement_id=? AND respondent_name=?",
                        (measurement_id, respondent),
                    ).fetchone()

                if already:
                        conn.commit()
                        flash(t("already_submitted"), "error")
                else:
                        conn.execute(
                            "INSERT INTO responses "
                            "(measurement_id, respondent_name, answers_json, created_at) "
                            "VALUES(?,?,?,?)",
                            (
                                measurement_id,
                                respondent,
                                json.dumps(answers, ensure_ascii=False),
                                datetime.utcnow().isoformat(),
                            ),
                        )
                        conn.commit()

                        # Post/Redirect/Get
                return redirect(
                            url_for(
                                "user_questionnaire",
                                lang=get_lang(),
                                submitted="1",
                            )
                        )

            except (
                        sqlite3.IntegrityError,
                        psycopg2.IntegrityError if psycopg2 else sqlite3.IntegrityError,
            ):
                    conn.rollback()
                    flash(t("already_submitted"), "error")

            finally:
                conn.close()

    return render_template(
        "user_questionnaire.html",
        measurement=measurement,
        names=names,
        questions=mq,
        selected_answers=selected_answers,
        selected_respondent=selected_respondent,
        submitted=request.method == "GET" and request.args.get("submitted") == "1",
    )


@app.get("/admin/results/<int:measurement_id>")
@admin_required
def admin_results(measurement_id):
    measurement, questionnaire, roster, mq = load_measurement(measurement_id)
    if not measurement:
        return redirect(url_for("admin_dashboard", lang=get_lang()))
    names = json.loads(roster["names_json"])

    conn = get_db()
    responses = conn.execute("SELECT * FROM responses WHERE measurement_id = ?", (measurement_id,)).fetchall()
    conn.close()

    selected_indices = [item["question_index"] for item in mq if item["include_sociogram"]]
    functional_indices = [item["question_index"] for item in mq if not item["include_sociogram"]]

    sympathy_metrics = compute_combined_metrics(names, responses, selected_indices) if selected_indices else compute_metrics_for_questions(names, responses, [])
    functional_metrics = compute_combined_metrics(names, responses, functional_indices) if functional_indices else compute_metrics_for_questions(names, responses, [])

    selected_indices_display = [idx + 1 for idx in selected_indices]
    functional_indices_display = [idx + 1 for idx in functional_indices]

    combined_metrics = compute_combined_metrics(names, responses, selected_indices) if selected_indices else None
    sympathy_interpretations = build_metric_interpretations(sympathy_metrics, get_lang()) if selected_indices else []
    aggregate_rows = []
    if selected_indices:
        aggregate_rows.append(metrics_row(TABLE_LABELS[get_lang()]["sympathy_network"], sympathy_metrics, get_lang()))
    if functional_indices:
        aggregate_rows.append(metrics_row(TABLE_LABELS[get_lang()]["functional_network"], functional_metrics, get_lang()))
    if selected_indices and functional_indices:
        all_metrics = compute_combined_metrics(names, responses, selected_indices + functional_indices)
        aggregate_rows.append(metrics_row(TABLE_LABELS[get_lang()]["full_network"], all_metrics, get_lang()))

    question_blocks = [{"item": item} for item in mq]
    name_summary_rows = build_name_summary_rows(names, mq, sympathy_metrics, functional_metrics, get_lang())
    network_role_rows = compute_network_role_rows(names, sympathy_metrics, get_lang()) if selected_indices else []
    individual_profiles = build_individual_profiles(names, sympathy_metrics, get_lang()) if selected_indices else {}
    team_communities = detect_communities(names, sympathy_metrics) if selected_indices else None
    name_question_breakdown = build_name_question_breakdown(names, responses, mq, get_lang())

    return render_template(
        "admin_results.html",
        measurement=measurement,
        questionnaire=questionnaire,
        roster=roster,
        names=names,
        responses=responses,
        question_blocks=question_blocks,
        selected_indices=selected_indices,
        selected_indices_display=selected_indices_display,
        functional_indices=functional_indices,
        functional_indices_display=functional_indices_display,
        combined_metrics=combined_metrics,
        aggregate_rows=aggregate_rows,
        name_summary_rows=name_summary_rows,
        network_role_rows=network_role_rows,
        individual_profiles=individual_profiles,
        team_communities=team_communities,
        name_question_breakdown=name_question_breakdown,
        sympathy_interpretations=sympathy_interpretations,
    )


@app.get("/admin/team-network/<int:measurement_id>.png")
@admin_required
def team_network_png(measurement_id):
    measurement, _, roster, mq = load_measurement(measurement_id)
    if not measurement:
        return t("not_found"), 404
    names = json.loads(roster["names_json"])
    indices = [item["question_index"] for item in mq if item["include_sociogram"]]
    if not indices:
        return t("no_sympathy_network_selected"), 404
    conn = get_db()
    responses = conn.execute("SELECT * FROM responses WHERE measurement_id = ?", (measurement_id,)).fetchall()
    conn.close()
    metrics = compute_combined_metrics(names, responses, indices)
    communities = detect_communities(names, metrics)
    try:
        img = draw_sociogram(
            names,
            metrics,
            "Csapathálózati térkép" if get_lang() == "hu" else "Team network map",
            node_groups=communities.get("membership", {}),
            lang=get_lang(),
        )
    except Exception as exc:
        return f"Team network generation failed: {exc}", 500
    return send_file(img, mimetype="image/png")


@app.get("/admin/individual-sociogram/<int:measurement_id>.png")
@admin_required
def individual_sociogram_png(measurement_id):
    measurement, _, roster, mq = load_measurement(measurement_id)
    if not measurement:
        return t("not_found"), 404
    names = json.loads(roster["names_json"])
    selected_name = request.args.get("name", "")
    if selected_name not in names:
        return t("participant_not_found"), 404
    indices = [item["question_index"] for item in mq if item["include_sociogram"]]
    if not indices:
        return t("no_sympathy_network_selected"), 404
    conn = get_db()
    responses = conn.execute("SELECT * FROM responses WHERE measurement_id = ?", (measurement_id,)).fetchall()
    conn.close()
    full_metrics = compute_combined_metrics(names, responses, indices)
    neighbors = {selected_name}
    for source, target in full_metrics["edge_set"]:
        if source == selected_name:
            neighbors.add(target)
        elif target == selected_name:
            neighbors.add(source)
    ego_names = [name for name in names if name in neighbors]
    ego_metrics = compute_combined_metrics(ego_names, responses, indices)
    try:
        img = draw_sociogram(ego_names, ego_metrics, (f"{selected_name} – közvetlen kapcsolati háló" if get_lang() == "hu" else f"{selected_name} – direct relationship network"), lang=get_lang())
    except Exception as exc:
        return f"Sociogram generation failed: {exc}", 500
    return send_file(img, mimetype="image/png")


@app.get("/admin/sociogram/<int:measurement_id>/<int:question_index>.png")
@admin_required
def sociogram_png(measurement_id, question_index):
    measurement, _, roster, _ = load_measurement(measurement_id)
    if not measurement:
        return "Not found", 404
    names = json.loads(roster["names_json"])

    conn = get_db()
    responses = conn.execute("SELECT * FROM responses WHERE measurement_id=?", (measurement_id,)).fetchall()
    conn.close()

    metrics = compute_metrics(names, responses, question_index)
    try:
        img = draw_sociogram(names, metrics, f"Q{question_index + 1}", lang=get_lang())
    except RuntimeError as exc:
        return str(exc), 503
    return send_file(img, mimetype="image/png")


@app.get("/admin/sociogram/combined/<int:measurement_id>.png")
@admin_required
def sociogram_combined_png(measurement_id):
    measurement, _, roster, mq = load_measurement(measurement_id)
    if not measurement:
        return "Not found", 404
    names = json.loads(roster["names_json"])

    selected_indices = [item["question_index"] for item in mq if item["include_sociogram"]]
    if not selected_indices:
        return t("no_sympathy_network_selected"), 400

    conn = get_db()
    responses = conn.execute("SELECT * FROM responses WHERE measurement_id=?", (measurement_id,)).fetchall()
    conn.close()

    metrics = compute_combined_metrics(names, responses, selected_indices)
    try:
        label = ",".join(str(i + 1) for i in selected_indices)
        img = draw_sociogram(names, metrics, (f"Összesített kérdések: {label}" if get_lang() == "hu" else f"Combined questions: {label}"), lang=get_lang())
    except RuntimeError as exc:
        return str(exc), 503
    return send_file(img, mimetype="image/png")


@app.get("/admin/export/excel/<int:measurement_id>")
@admin_required
def export_excel(measurement_id):
    measurement, _, roster, mq = load_measurement(measurement_id)
    if not measurement or not roster:
        session.pop("user_measurement_id", None)
        return redirect(url_for("user_login", lang=get_lang()))
    names = json.loads(roster["names_json"])

    conn = get_db()
    responses = conn.execute("SELECT * FROM responses WHERE measurement_id=?", (measurement_id,)).fetchall()
    conn.close()

    selected_indices = [item["question_index"] for item in mq if item["include_sociogram"]]
    functional_indices = [item["question_index"] for item in mq if not item["include_sociogram"]]

    summary_rows = []
    if selected_indices:
        sympathy_metrics = compute_combined_metrics(names, responses, selected_indices)
        summary_rows.append(metrics_row(TABLE_LABELS[get_lang()]["sympathy_network"], sympathy_metrics, get_lang()))
    else:
        sympathy_metrics = compute_metrics_for_questions(names, responses, [])

    if functional_indices:
        functional_metrics = compute_combined_metrics(names, responses, functional_indices)
        summary_rows.append(metrics_row(TABLE_LABELS[get_lang()]["functional_network"], functional_metrics, get_lang()))
    else:
        functional_metrics = compute_metrics_for_questions(names, responses, [])

    if selected_indices and functional_indices:
        all_metrics = compute_combined_metrics(names, responses, selected_indices + functional_indices)
        summary_rows.append(metrics_row(TABLE_LABELS[get_lang()]["full_network"], all_metrics, get_lang()))

    raw_rows = []
    for row in responses:
        answers = json.loads(row["answers_json"])
        base = {TEXTS[get_lang()]["respondent"]: row["respondent_name"], TEXTS[get_lang()]["submitted"]: row["created_at"]}
        for item in mq:
            base[item["question_text"]] = ", ".join(answers.get(str(item["question_index"]), []))
        raw_rows.append(base)

    out = io.BytesIO()
    name_summary_rows = build_name_summary_rows(names, mq, sympathy_metrics, functional_metrics, get_lang())
    network_role_rows = compute_network_role_rows(names, sympathy_metrics, get_lang()) if selected_indices else []
    individual_profiles = build_individual_profiles(names, sympathy_metrics, get_lang()) if selected_indices else {}
    name_question_breakdown = build_name_question_breakdown(names, responses, mq, get_lang())

    with pd.ExcelWriter(out, engine="openpyxl") as writer:
        pd.DataFrame(summary_rows).to_excel(writer, index=False, sheet_name=TEXTS[get_lang()]["excel_summary"])
        pd.DataFrame(raw_rows).to_excel(writer, index=False, sheet_name=TEXTS[get_lang()]["excel_responses"])
        pd.DataFrame(name_summary_rows).to_excel(writer, index=False, sheet_name=TEXTS[get_lang()]["excel_name_summary"])
        if network_role_rows:
            pd.DataFrame(network_role_rows).to_excel(writer, index=False, sheet_name=TEXTS[get_lang()]["excel_roles"])
        pd.DataFrame(name_question_breakdown).to_excel(writer, index=False, sheet_name=TEXTS[get_lang()]["excel_question_breakdown"])
    out.seek(0)
    return send_file(
        out,
        as_attachment=True,
        download_name=f"measurement_{measurement_id}_results.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.get("/admin/export/pdf/<int:measurement_id>")
@admin_required
def export_pdf(measurement_id):
    measurement, _, roster, mq = load_measurement(measurement_id)
    if not measurement or not roster:
        session.pop("user_measurement_id", None)
        return redirect(url_for("user_login", lang=get_lang()))
    names = json.loads(roster["names_json"])

    conn = get_db()
    responses = conn.execute("SELECT * FROM responses WHERE measurement_id=?", (measurement_id,)).fetchall()
    conn.close()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()
    story = [Paragraph(f"{TEXTS[get_lang()]['pdf_report_title']}: {measurement['name']}", styles["Title"]), Spacer(1, 12)]

    selected_indices = [item["question_index"] for item in mq if item["include_sociogram"]]
    if selected_indices:
        combined_metrics = compute_combined_metrics(names, responses, selected_indices)
        story.append(Paragraph(TEXTS[get_lang()]["pdf_sympathy_title"], styles["Heading3"]))
        labels = TABLE_LABELS[get_lang()]
        data = [
            [labels["density"], f"{combined_metrics['density']:.3f}"],
            [labels["mutual_person_ratio"], f"{combined_metrics['classical']['Koi_person_ratio']:.3f}"],
            [labels["mutual_per_person"], f"{combined_metrics['classical']['Si_mutual_dyads_per_person']:.3f}"],
            [labels["cohesion"], f"{combined_metrics['classical']['Koi_dyad_ratio']:.3f}"],
            [labels["vi_binary"], f"{combined_metrics['classical']['Vi_binary']:.3f}"],
            [labels["vi_weighted"], f"{combined_metrics['classical']['Vi_weighted']:.3f}"],
            [labels["reciprocal_pairs"], str(combined_metrics["reciprocal_pairs"])],
            [labels["isolates"], str(combined_metrics["isolates"])],
        ]
        table = Table(data, colWidths=[280, 120])
        table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke)]))
        story.append(table)
        story.append(Spacer(1, 10))

        story.append(Paragraph(TEXTS[get_lang()]["pdf_interpretation_title"], styles["Heading3"]))
        for item in build_metric_interpretations(combined_metrics, get_lang()):
            story.append(Paragraph(f"• {item['name']}: {item['value']} – {item['text']}", styles["BodyText"]))
        story.append(Spacer(1, 8))

        try:
            label = ",".join(str(i + 1) for i in selected_indices)
            img_buf = draw_sociogram(names, combined_metrics, (f"Összesített szociogram – kérdések: {label}" if get_lang() == "hu" else f"Combined sociogram – questions: {label}"), lang=get_lang())
            story.append(Paragraph(TEXTS[get_lang()]["pdf_sociogram_title"], styles["Heading3"]))
            story.append(Paragraph(TEXTS[get_lang()]["pdf_legend"], styles["BodyText"]))
            story.append(Spacer(1, 6))
            story.append(RLImage(img_buf, width=500, height=380))
            story.append(Spacer(1, 12))
        except RuntimeError:
            story.append(Paragraph(TEXTS[get_lang()]["pdf_image_unavailable"], styles["BodyText"]))
            story.append(Spacer(1, 10))
    else:
        story.append(Paragraph(TEXTS[get_lang()]["pdf_no_sociogram"], styles["BodyText"]))

    doc.build(story)
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name=f"measurement_{measurement_id}_results.pdf", mimetype="application/pdf")


init_db()

if __name__ == "__main__":
    app.run(debug=True)
