from __future__ import annotations
from datetime import datetime
from pathlib import Path
import pandas as pd
import streamlit as st
from sqlalchemy import select

from scout.db import (init_db, SessionLocal, Listing, Source, PriceHistory, Visit,
                      get_settings, save_settings, backup_database)
from scout.logging import configure_logging

configure_logging()
from scout.alerts import send_email_alerts
from scout.ingest import import_csv, run_enabled_sources, upsert_listing, extract_url
from scout.scoring import ScoreInput, score_listing
from scout.veille import (
    build_run_summary,
    build_source_rows,
    count_active_sources,
    format_priority_rows,
    get_alert_threshold,
    get_priority_opportunities,
    is_email_alert_enabled,
)

init_db()
st.set_page_config(page_title="Scout — Assistant d'acquisition", page_icon="🔎", layout="wide")
st.title("Scout — Assistant d’acquisition")
st.caption("Camions-laboratoires, fourgons et matériel professionnel — analyse locale, sans abonnement.")
STATUS=["nouveau","à analyser","contacté","visite prévue","négociation","écarté","acheté"]
CATS=["camion-labo","fourgon","camion-frigo","food-truck","vehicule","materiel","equipement","local","atelier"]

def money(v): return f"{float(v or 0):,.0f} €".replace(","," ")
@st.cache_data(ttl=10)
def load_df():
    with SessionLocal() as db: rows=list(db.scalars(select(Listing).order_by(Listing.score.desc(),Listing.updated_at.desc())).all())
    return pd.DataFrame([{"id":x.id,"score":x.score,"titre":x.title,"prix":x.price,"coût total":x.total_estimated_cost,
        "valeur marché":x.market_value,"plafond conseillé":x.negotiation_ceiling,"km":x.mileage,"année":x.year,
        "volume m³":x.volume_m3,"charge utile kg":x.payload_kg,"PTAC kg":x.ptac_kg,"lieu":x.location,
        "catégorie":x.category,"statut":x.status,"recommandation":x.recommendation,"analyse":x.score_details,
        "source":x.source,"url":x.url,"favori":x.favorite,"mise à jour":x.updated_at} for x in rows])
def refresh(): st.cache_data.clear()
def listing_label(i):
    df=load_df(); row=df[df.id==i].iloc[0]; return f"#{i} — {row['titre']} — {money(row['prix'])} — {row['score']}/100"

def build_score_input(obj, db):
    visits = list(db.scalars(select(Visit).where(Visit.listing_id == obj.id)).all())
    quality = 0
    if visits:
        v = visits[-1]
        quality = ((v.mechanical_score + v.body_score + v.interior_score) / 3 - 5) * 1.6
        if not v.documents_ok:
            quality -= 2
    return ScoreInput(
        category=obj.category,
        price=obj.price,
        mileage=obj.mileage,
        year=obj.year,
        volume_m3=obj.volume_m3,
        payload_kg=obj.payload_kg,
        total_estimated_cost=obj.total_estimated_cost,
        market_value=obj.market_value,
        has_url=bool(obj.url),
        description_length=len(obj.description or ""),
        ptac_kg=obj.ptac_kg,
        critair=obj.critair,
        visit_quality=quality,
        fuel=obj.fuel,
        length_mm=obj.length_mm,
        width_mm=obj.width_mm,
        height_mm=obj.height_mm,
    )


def rescore(obj, db):
    s = get_settings()
    r = score_listing(build_score_input(obj, db), s)
    obj.score = r.score
    obj.score_details = " • ".join(r.details)
    obj.recommendation = r.recommendation
    if not obj.negotiation_ceiling:
        obj.negotiation_ceiling = r.negotiation_ceiling

page = st.sidebar.radio("Navigation",["Tableau de bord","Veille maintenant","Annonces","Fiche dossier","Ajouter / importer","Comparer","Sources","Maintenance","Paramètres","Guide"])

if page=="Tableau de bord":
    df=load_df(); c1,c2,c3,c4,c5=st.columns(5)
    c1.metric("Annonces",len(df)); c2.metric("Prioritaires ≥ 80",int((df.score>=80).sum()) if not df.empty else 0)
    c3.metric("Budget ≤ 15 k€",int((df.prix<=15000).sum()) if not df.empty else 0); c4.metric("Favoris",int(df.favori.sum()) if not df.empty else 0)
    c5.metric("Visites",sum(1 for _ in SessionLocal().scalars(select(Visit)).all()))
    if df.empty: st.info("Aucune annonce. Importez le fichier d’exemple ou ajoutez une annonce.")
    else:
        st.subheader("Décisions prioritaires")
        cols=["id","score","titre","prix","coût total","plafond conseillé","km","année","charge utile kg","recommandation","url"]
        st.dataframe(df[df.score>=80][cols].head(20),use_container_width=True,hide_index=True,column_config={"url":st.column_config.LinkColumn("Lien")})
        st.subheader("Répartition du portefeuille")
        chart=df.groupby("recommandation").size().rename("annonces")
        st.bar_chart(chart)

elif page=="Veille maintenant":
    st.subheader("Lancer la veille configurée")
    active_sources = count_active_sources()
    if active_sources == 0:
        st.warning("Aucune source RSS active n’est configurée. Ajoutez une source dans l’onglet Sources pour lancer la veille.")
    if st.button("Lancer toutes les sources",type="primary"):
        start = datetime.utcnow()
        with st.spinner("Analyse en cours..."):
            results = run_enabled_sources()
            refresh()
        end = datetime.utcnow()
        summary = build_run_summary(results, active_sources, start, end)
        st.success("Veille terminée")
        st.markdown("### Résumé de la veille")
        cols = st.columns(4)
        cols[0].metric("Sources configurées", summary["configured_sources"])
        cols[1].metric("Sources exécutées", summary["executed_sources"])
        cols[2].metric("Sources réussies", summary["success_count"])
        cols[3].metric("Sources en erreur", summary["error_count"])
        cols = st.columns(4)
        cols[0].metric("Annonces créées", summary["created_total"])
        cols[1].metric("Annonces mises à jour", summary["updated_total"])
        cols[2].metric("Heure de début", summary["start"].strftime("%Y-%m-%d %H:%M:%S UTC"))
        cols[3].metric("Heure de fin", summary["end"].strftime("%Y-%m-%d %H:%M:%S UTC"))
        st.write(f"Durée totale : **{summary['duration_seconds']} secondes**")
        st.markdown("### Résultat par source")
        if results:
            source_rows = build_source_rows(results)
            st.dataframe(source_rows, use_container_width=True, hide_index=True)
        else:
            st.info("Aucune source n’a été exécutée.")
        st.markdown("### Opportunités prioritaires")
        threshold = get_alert_threshold()
        priority_listings = get_priority_opportunities(threshold)
        if priority_listings:
            priority_rows = format_priority_rows(priority_listings)
            if priority_rows:
                st.dataframe(priority_rows, use_container_width=True, hide_index=True)
        else:
            st.info("Aucune opportunité prioritaire détectée.")
        if is_email_alert_enabled():
            if st.button("Envoyer les alertes e-mail maintenant"):
                count = send_email_alerts()
                if count:
                    st.success(f"{count} e-mail(s) d’alerte envoyés.")
                else:
                    st.info("Aucun e-mail envoyé.")
    st.info("La veille dépend des flux RSS ajoutés. Pour les autres plateformes, utilisez leur alerte officielle puis importez l’annonce ou son URL.")
    queries={"Fourgons 12–17 m³":"fourgon utilitaire L3H2 L4H3 occasion 15000 euros","Camions frigorifiques":"camion frigorifique 3.5t occasion",
             "Food trucks":"food truck occasion à réaménager","Enchères":"vente enchères utilitaire fourgon camion magasin","Matériel":"liquidation judiciaire matériel boulangerie restauration"}
    cols=st.columns(2)
    for i,(label,q) in enumerate(queries.items()): cols[i%2].link_button(label,"https://www.google.com/search?q="+q.replace(" ","+"))

elif page=="Annonces":
    df=load_df(); a,b,c=st.columns(3); min_score=a.slider("Score minimum",0,100,40); cat=b.selectbox("Catégorie",["Toutes"]+CATS); status=c.selectbox("Statut",["Tous"]+STATUS)
    if df.empty: st.info("Aucune annonce enregistrée.")
    else:
        view=df[df.score>=min_score]
        if cat!="Toutes": view=view[view["catégorie"]==cat]
        if status!="Tous": view=view[view.statut==status]
        st.dataframe(view,use_container_width=True,hide_index=True,column_config={"url":st.column_config.LinkColumn("Lien")})

elif page=="Fiche dossier":
    df=load_df()
    if df.empty: st.info("Ajoutez d’abord une annonce.")
    else:
        selected=st.selectbox("Dossier",df.id.tolist(),format_func=listing_label)
        with SessionLocal() as db:
            x=db.get(Listing,int(selected))
            a,b,c,d=st.columns(4); a.metric("Score",f"{x.score}/100"); b.metric("Prix",money(x.price)); c.metric("Coût complet",money(x.total_estimated_cost)); d.metric("Plafond conseillé",money(x.negotiation_ceiling))
            st.markdown(f"### {x.title}"); st.write(x.recommendation); st.caption(x.score_details or "Analyse incomplète")
            tabs=st.tabs(["Informations","Modifier","Prix","Visite","Notes"])
            with tabs[0]:
                c1,c2,c3=st.columns(3)
                c1.write(f"**Marque / modèle :** {x.make} {x.model}"); c1.write(f"**Moteur :** {x.engine_name or '—'}"); c1.write(f"**Énergie :** {x.fuel or '—'}")
                c2.write(f"**Année :** {x.year or '—'}"); c2.write(f"**Kilométrage :** {x.mileage or '—'} km"); c2.write(f"**Crit’Air :** {x.critair or '—'}")
                c3.write(f"**Volume :** {x.volume_m3 or '—'} m³"); c3.write(f"**Charge utile :** {x.payload_kg or '—'} kg"); c3.write(f"**PTAC :** {x.ptac_kg or '—'} kg")
                st.write(f"**Dimensions utiles :** {x.length_mm or '—'} × {x.width_mm or '—'} × {x.height_mm or '—'} mm")
                st.write(f"**Localisation :** {x.location or '—'} — **Vendeur :** {x.seller or '—'} — **Téléphone :** {x.phone or '—'}")
                if x.url: st.link_button("Ouvrir l’annonce",x.url)
                st.write(x.description or "Aucune description.")
                score_result = score_listing(build_score_input(x, db), get_settings())
                st.markdown("### Analyse du score")
                status_badge = {
                    "positif": "✔️ Positif",
                    "neutre": "➖ Neutre",
                    "négatif": "❌ Négatif",
                    "inconnu": "❓ Inconnu",
                }
                score_rows = []
                for item in score_result.detail_items:
                    score_rows.append({
                        "Critère": item["label"],
                        "Points": item["points"],
                        "Maximum": item["max_points"],
                        "Statut": status_badge.get(item.get("status", "").lower(), item.get("status", "")),
                        "Explication": item["reason"],
                    })
                if score_rows:
                    st.dataframe(pd.DataFrame(score_rows), use_container_width=True, hide_index=True)
                else:
                    st.info("Aucun critère de score disponible.")
            with tabs[1]:
                with st.form("edit"):
                    title=st.text_input("Titre",x.title); url=st.text_input("URL",x.url); category=st.selectbox("Catégorie",CATS,index=CATS.index(x.category) if x.category in CATS else 0)
                    c1,c2,c3,c4=st.columns(4); price=c1.number_input("Prix",value=float(x.price)); market_value=c2.number_input("Valeur marché",value=float(x.market_value)); total_estimated_cost=c3.number_input("Coût complet",value=float(x.total_estimated_cost)); negotiation_ceiling=c4.number_input("Plafond",value=float(x.negotiation_ceiling))
                    c1,c2,c3,c4=st.columns(4); year=c1.number_input("Année",value=int(x.year)); mileage=c2.number_input("Kilométrage",value=int(x.mileage)); volume_m3=c3.number_input("Volume m³",value=float(x.volume_m3)); payload_kg=c4.number_input("Charge utile kg",value=int(x.payload_kg))
                    c1,c2,c3,c4=st.columns(4); ptac_kg=c1.number_input("PTAC kg",value=int(x.ptac_kg)); critair=c2.text_input("Crit’Air",x.critair); make=c3.text_input("Marque",x.make); model=c4.text_input("Modèle",x.model)
                    c1,c2,c3=st.columns(3); engine_name=c1.text_input("Moteur",x.engine_name); fuel=c2.text_input("Énergie",x.fuel); gearbox=c3.text_input("Boîte",x.gearbox)
                    c1,c2,c3=st.columns(3); length_mm=c1.number_input("Longueur utile mm",value=int(x.length_mm)); width_mm=c2.number_input("Largeur utile mm",value=int(x.width_mm)); height_mm=c3.number_input("Hauteur utile mm",value=int(x.height_mm))
                    location=st.text_input("Localisation",x.location); seller=st.text_input("Vendeur",x.seller); phone=st.text_input("Téléphone",x.phone); description=st.text_area("Description",x.description)
                    status=st.selectbox("Statut",STATUS,index=STATUS.index(x.status) if x.status in STATUS else 0); favorite=st.checkbox("Favori",value=x.favorite)
                    submit=st.form_submit_button("Enregistrer et recalculer",type="primary")
                if submit:
                    old=x.price
                    for k,v in locals().copy().items():
                        if k in {"title","url","category","price","market_value","total_estimated_cost","negotiation_ceiling","year","mileage","volume_m3","payload_kg","ptac_kg","critair","make","model","engine_name","fuel","gearbox","length_mm","width_mm","height_mm","location","seller","phone","description","status","favorite"}: setattr(x,k,v)
                    rescore(x,db); x.updated_at=datetime.utcnow(); db.add(x); db.flush()
                    if abs(float(old or 0)-float(x.price or 0))>.01: db.add(PriceHistory(listing_id=x.id,price=x.price,note="modification manuelle"))
                    db.commit(); refresh(); st.success("Dossier mis à jour")
            with tabs[2]:
                hist=list(db.scalars(select(PriceHistory).where(PriceHistory.listing_id==x.id).order_by(PriceHistory.recorded_at)).all())
                if hist:
                    ph=pd.DataFrame([{"date":h.recorded_at,"prix":h.price,"note":h.note} for h in hist]); st.line_chart(ph.set_index("date")["prix"]); st.dataframe(ph,use_container_width=True,hide_index=True)
                else: st.info("Aucun historique de prix.")
                with st.form("priceadd"):
                    np=st.number_input("Nouveau prix constaté",value=float(x.price)); note=st.text_input("Note",value="baisse ou nouvelle annonce")
                    if st.form_submit_button("Enregistrer le prix"):
                        x.price=np; db.add(PriceHistory(listing_id=x.id,price=np,note=note)); rescore(x,db); db.commit(); refresh(); st.success("Prix enregistré")
            with tabs[3]:
                with st.form("visit"):
                    date=st.date_input("Date de visite"); c1,c2,c3=st.columns(3); mechanical=c1.slider("Mécanique /10",0,10,5); body=c2.slider("Carrosserie /10",0,10,5); interior=c3.slider("Intérieur /10",0,10,5)
                    corrosion=st.selectbox("Corrosion",["inconnue","aucune visible","légère","importante"]); docs=st.checkbox("Documents vérifiés"); test=st.checkbox("Essai routier satisfaisant")
                    repairs=st.number_input("Réparations estimées",min_value=0.0); vnotes=st.text_area("Compte rendu")
                    if st.form_submit_button("Enregistrer la visite",type="primary"):
                        db.add(Visit(listing_id=x.id,visit_date=datetime.combine(date,datetime.min.time()),mechanical_score=mechanical,body_score=body,interior_score=interior,corrosion=corrosion,documents_ok=docs,test_drive_ok=test,notes=vnotes,estimated_repairs=repairs)); db.flush(); rescore(x,db); db.commit(); refresh(); st.success("Visite enregistrée et score recalculé")
                visits=list(db.scalars(select(Visit).where(Visit.listing_id==x.id).order_by(Visit.visit_date.desc())).all())
                if visits: st.dataframe(pd.DataFrame([{"date":v.visit_date,"mécanique":v.mechanical_score,"carrosserie":v.body_score,"intérieur":v.interior_score,"corrosion":v.corrosion,"documents":v.documents_ok,"essai":v.test_drive_ok,"réparations":v.estimated_repairs,"notes":v.notes} for v in visits]),use_container_width=True,hide_index=True)
            with tabs[4]:
                notes=st.text_area("Notes privées",x.notes,height=250)
                if st.button("Enregistrer les notes"):
                    x.notes=notes; db.commit(); st.success("Notes enregistrées")

elif page=="Ajouter / importer":
    t1,t2,t3=st.tabs(["Analyser une URL","Saisie manuelle","Importer CSV"])
    with t1:
        url=st.text_input("Adresse de l’annonce"); category=st.selectbox("Catégorie",CATS,key="urlcat")
        if st.button("Analyser et enregistrer",type="primary"):
            try:
                with st.spinner("Lecture..."): data=extract_url(url,category); obj,created=upsert_listing(data); refresh()
                st.success(f"{'Ajoutée' if created else 'Mise à jour'} — {obj.score}/100 — {obj.recommendation}")
            except Exception as exc: st.error(f"Lecture impossible : {exc}. Utilisez la saisie manuelle.")
    with t2:
        with st.form("manual"):
            title=st.text_input("Titre"); url=st.text_input("URL",key="manualurl"); category=st.selectbox("Catégorie",CATS,key="manualcat")
            c1,c2,c3=st.columns(3); price=c1.number_input("Prix (€)",min_value=0.0); mileage=c2.number_input("Kilométrage",min_value=0); year=c3.number_input("Année",min_value=0,max_value=2100)
            c1,c2,c3=st.columns(3); volume_m3=c1.number_input("Volume m³",min_value=0.0); payload_kg=c2.number_input("Charge utile kg",min_value=0); ptac_kg=c3.number_input("PTAC kg",min_value=0)
            c1,c2,c3=st.columns(3); market_value=c1.number_input("Valeur marché",min_value=0.0); total_estimated_cost=c2.number_input("Coût total",min_value=0.0); location=c3.text_input("Localisation")
            description=st.text_area("Description"); submit=st.form_submit_button("Enregistrer et analyser",type="primary")
        if submit:
            obj,created=upsert_listing(locals()); refresh(); st.success(f"{'Créée' if created else 'Mise à jour'} — {obj.score}/100 — {obj.recommendation}")
    with t3:
        file=st.file_uploader("Fichier CSV",type=["csv"])
        if file and st.button("Importer le CSV"):
            try: st.success(import_csv(file)); refresh()
            except Exception as exc: st.error(str(exc))

elif page=="Comparer":
    df=load_df()
    if df.empty: st.info("Ajoutez d’abord des annonces.")
    else:
        chosen=st.multiselect("Choisissez 2 à 5 annonces",df.id.tolist(),max_selections=5,format_func=listing_label)
        if chosen:
            cols=["id","score","titre","prix","coût total","valeur marché","plafond conseillé","km","année","volume m³","charge utile kg","PTAC kg","recommandation","url"]
            st.dataframe(df[df.id.isin(chosen)][cols].set_index("id").T,use_container_width=True,column_config={"url":st.column_config.LinkColumn("Lien")})
            with SessionLocal() as db:
                for listing_id in chosen:
                    x = db.get(Listing, int(listing_id))
                    if x is None:
                        continue
                    result = score_listing(build_score_input(x, db), get_settings())
                    with st.expander(f"Détails du score pour #{x.id} – {x.title}"):
                        st.write(f"**Score total :** {result.score}/100 — {result.recommendation}")
                        for line in result.summary_lines:
                            st.write(f"- {line}")

elif page=="Sources":
    st.write("Ajoutez des flux RSS officiels ou issus de vos propres alertes.")
    st.write("Déposez vos alertes Leboncoin au format .eml dans data/inbox/leboncoin, puis lancez la veille.")
    with st.form("source"):
        name=st.text_input("Nom"); endpoint=st.text_input("URL RSS"); category=st.selectbox("Catégorie",CATS)
        if st.form_submit_button("Ajouter"):
            with SessionLocal() as db:
                db.add(Source(name=name,kind="rss",endpoint=endpoint,category=category,enabled=True))
                try: db.commit(); st.success("Source ajoutée")
                except Exception as exc: db.rollback(); st.error(str(exc))
    with SessionLocal() as db: sources=list(db.scalars(select(Source).order_by(Source.name)).all())
    st.dataframe(pd.DataFrame([{"id":x.id,"nom":x.name,"url":x.endpoint,"catégorie":x.category,"active":x.enabled,"dernier lancement":x.last_run_at,"résultat":x.last_result} for x in sources]),use_container_width=True,hide_index=True)

elif page=="Maintenance":
    st.subheader("Sauvegarde")
    st.write("Crée une copie de la base avant toute modification importante.")
    if st.button("Créer une sauvegarde maintenant",type="primary"):
        p=backup_database(); st.success(f"Sauvegarde créée : {p.name}")
    st.subheader("Recalcul des scores")
    if st.button("Recalculer toutes les annonces"):
        with SessionLocal() as db:
            rows=list(db.scalars(select(Listing)).all())
            for x in rows: rescore(x,db)
            db.commit()
        refresh(); st.success(f"{len(rows)} annonces recalculées")
    st.subheader("Exporter")
    df=load_df()
    if not df.empty: st.download_button("Télécharger les annonces en CSV",df.to_csv(index=False).encode("utf-8-sig"),"scout_annonces.csv","text/csv")

elif page=="Paramètres":
    s=get_settings()
    with st.form("settings"):
        st.subheader("Profil d’achat")
        a,b,c=st.columns(3); vals={}; vals["budget_target_min"]=a.number_input("Budget minimum",value=float(s["budget_target_min"])); vals["budget_target_max"]=b.number_input("Budget cible maximum",value=float(s["budget_target_max"])); vals["budget_exceptional_max"]=c.number_input("Analyse exceptionnelle",value=float(s["budget_exceptional_max"]))
        a,b,c=st.columns(3); vals["preferred_volume_min"]=a.number_input("Volume min",value=float(s["preferred_volume_min"])); vals["preferred_volume_max"]=b.number_input("Volume max",value=float(s["preferred_volume_max"])); vals["preferred_payload_min"]=c.number_input("Charge utile souhaitée",value=float(s["preferred_payload_min"]))
        a,b,c=st.columns(3); vals["max_mileage"]=a.number_input("Kilométrage maximal",value=float(s["max_mileage"])); vals["min_year"]=b.number_input("Année minimale",value=float(s["min_year"])); vals["alert_threshold"]=c.number_input("Seuil prioritaire",value=float(s["alert_threshold"]))
        a,b,c,d=st.columns(4); vals["estimated_transport"]=a.number_input("Transport",value=float(s["estimated_transport"])); vals["estimated_repairs"]=b.number_input("Réparations",value=float(s["estimated_repairs"])); vals["estimated_admin"]=c.number_input("Administratif",value=float(s["estimated_admin"])); vals["estimated_basic_fitout"]=d.number_input("Aménagement",value=float(s["estimated_basic_fitout"]))
        if st.form_submit_button("Enregistrer",type="primary"): save_settings(vals); st.success("Paramètres enregistrés. Utilisez Maintenance pour recalculer les anciens dossiers.")

elif page=="Guide":
    st.markdown("""
### Démarrage recommandé
1. Ajoutez une annonce réelle ou importez `sample_listings.csv`.
2. Ouvrez **Fiche dossier** et complétez le PTAC, la charge utile, le volume et la valeur de marché.
3. Enregistrez les changements de prix et les visites.
4. Comparez seulement les dossiers suffisamment documentés.
5. Créez régulièrement une sauvegarde dans **Maintenance**.

### Lecture du score
- **88–100** : contacter rapidement, sous réserve de contrôle.
- **80–87** : analyser puis contacter.
- **68–79** : surveiller ou négocier.
- **50–67** : informations insuffisantes.
- **< 50** : généralement à éviter.

Scout reste un outil de tri. Il ne remplace pas l’expertise mécanique, la vérification administrative, la pesée réelle ni l’étude réglementaire du laboratoire.
""")
