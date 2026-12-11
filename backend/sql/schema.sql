-- Schéma PostgreSQL de l'API CADM (généré depuis les modèles SQLAlchemy, ordre de changement n° 04).
-- L'API crée ces tables toute seule au démarrage ; ce script sert à les voir ou à les créer depuis pgAdmin.
-- Dans pgAdmin : clic droit sur la base « cadm » > Query Tool, collez ce script puis F5.
-- La table « moyens » recense les moyens matériels des modules par commune. Les anciennes tables des sprints 1-2
-- (incidents, missions, alertes, renforts, anciens plans) restent dans les bases existantes, sans code.

CREATE TABLE modules (
	id SERIAL NOT NULL, 
	numero INTEGER NOT NULL, 
	nom VARCHAR(160) NOT NULL, 
	nom_arabe VARCHAR(160) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (numero)
);

CREATE TABLE parametres (
	id SERIAL NOT NULL, 
	delai_relance_minutes INTEGER NOT NULL, 
	seuil_escalade_wilaya INTEGER NOT NULL, 
	seuil_escalade_national INTEGER NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE permissions (
	code VARCHAR(64) NOT NULL, 
	libelle VARCHAR(160) NOT NULL, 
	PRIMARY KEY (code)
);

CREATE TABLE roles (
	code VARCHAR(32) NOT NULL, 
	libelle VARCHAR(80) NOT NULL, 
	groupe VARCHAR(60) NOT NULL, 
	description VARCHAR(255) NOT NULL, 
	PRIMARY KEY (code)
);

CREATE TABLE territoires (
	id SERIAL NOT NULL, 
	code VARCHAR(10), 
	nom VARCHAR(80) NOT NULL, 
	type VARCHAR(16) NOT NULL, 
	parent_id INTEGER, 
	latitude FLOAT, 
	longitude FLOAT, 
	demo BOOLEAN NOT NULL, 
	actif BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(parent_id) REFERENCES territoires (id)
);

CREATE TABLE types_catastrophe (
	code VARCHAR(4) NOT NULL, 
	libelle VARCHAR(120) NOT NULL, 
	consignes TEXT NOT NULL, 
	PRIMARY KEY (code)
);

CREATE TABLE modules_par_type (
	id SERIAL NOT NULL, 
	type_code VARCHAR(4) NOT NULL, 
	module_id INTEGER NOT NULL, 
	etape VARCHAR(16) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_module_par_type UNIQUE (type_code, module_id, etape), 
	FOREIGN KEY(type_code) REFERENCES types_catastrophe (code) ON DELETE CASCADE, 
	FOREIGN KEY(module_id) REFERENCES modules (id) ON DELETE CASCADE
);

CREATE INDEX ix_modules_par_type_type_code ON modules_par_type (type_code);

CREATE TABLE organismes (
	id SERIAL NOT NULL, 
	nom VARCHAR(120) NOT NULL, 
	sigle VARCHAR(20) NOT NULL, 
	module VARCHAR(160) NOT NULL, 
	module_id INTEGER, 
	territoire_id INTEGER, 
	actif BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (nom), 
	FOREIGN KEY(module_id) REFERENCES modules (id), 
	FOREIGN KEY(territoire_id) REFERENCES territoires (id)
);

CREATE INDEX ix_organismes_module_id ON organismes (module_id);

CREATE TABLE role_permissions (
	role_code VARCHAR(32) NOT NULL, 
	permission_code VARCHAR(64) NOT NULL, 
	PRIMARY KEY (role_code, permission_code), 
	FOREIGN KEY(role_code) REFERENCES roles (code) ON DELETE CASCADE, 
	FOREIGN KEY(permission_code) REFERENCES permissions (code) ON DELETE CASCADE
);

CREATE TABLE voisinages (
	id SERIAL NOT NULL, 
	territoire_a_id INTEGER NOT NULL, 
	territoire_b_id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_voisinage UNIQUE (territoire_a_id, territoire_b_id), 
	CONSTRAINT ck_voisinage_ordre CHECK (territoire_a_id < territoire_b_id), 
	FOREIGN KEY(territoire_a_id) REFERENCES territoires (id) ON DELETE CASCADE, 
	FOREIGN KEY(territoire_b_id) REFERENCES territoires (id) ON DELETE CASCADE
);

CREATE INDEX ix_voisinages_territoire_a_id ON voisinages (territoire_a_id);
CREATE INDEX ix_voisinages_territoire_b_id ON voisinages (territoire_b_id);

CREATE TABLE moyens (
	id SERIAL NOT NULL, 
	designation VARCHAR(120) NOT NULL, 
	type VARCHAR(16) NOT NULL, 
	organisme_id INTEGER NOT NULL, 
	territoire_id INTEGER, 
	commune VARCHAR(80) NOT NULL, 
	etat VARCHAR(16) NOT NULL, 
	modifie_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(organisme_id) REFERENCES organismes (id), 
	FOREIGN KEY(territoire_id) REFERENCES territoires (id)
);

CREATE INDEX ix_moyens_organisme_id ON moyens (organisme_id);
CREATE INDEX ix_moyens_territoire_id ON moyens (territoire_id);

CREATE TABLE utilisateurs (
	id SERIAL NOT NULL, 
	nom_complet VARCHAR(120) NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	telephone VARCHAR(20), 
	mot_de_passe_hash VARCHAR(100) NOT NULL, 
	role_code VARCHAR(32) NOT NULL, 
	organisme_id INTEGER, 
	territoire_id INTEGER, 
	module_id INTEGER, 
	disponible BOOLEAN NOT NULL, 
	actif BOOLEAN NOT NULL, 
	cree_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	modifie_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(role_code) REFERENCES roles (code), 
	FOREIGN KEY(organisme_id) REFERENCES organismes (id), 
	FOREIGN KEY(territoire_id) REFERENCES territoires (id), 
	FOREIGN KEY(module_id) REFERENCES modules (id)
);

CREATE UNIQUE INDEX ix_utilisateurs_email ON utilisateurs (email);
CREATE INDEX ix_utilisateurs_module_id ON utilisateurs (module_id);
CREATE INDEX ix_utilisateurs_organisme_id ON utilisateurs (organisme_id);
CREATE INDEX ix_utilisateurs_role_code ON utilisateurs (role_code);

CREATE TABLE journal (
	id SERIAL NOT NULL, 
	acteur_id INTEGER, 
	action VARCHAR(40) NOT NULL, 
	objet_type VARCHAR(30) NOT NULL, 
	objet_id INTEGER, 
	details JSON NOT NULL, 
	date TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(acteur_id) REFERENCES utilisateurs (id)
);

CREATE INDEX ix_journal_acteur_id ON journal (acteur_id);
CREATE INDEX ix_journal_action ON journal (action);
CREATE INDEX ix_journal_date ON journal (date);

CREATE TABLE notifications (
	id SERIAL NOT NULL, 
	destinataire_id INTEGER NOT NULL, 
	evenement VARCHAR(40) NOT NULL, 
	objet_type VARCHAR(30), 
	objet_id INTEGER, 
	message TEXT NOT NULL, 
	canal VARCHAR(16) NOT NULL, 
	cree_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	lu_le TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(destinataire_id) REFERENCES utilisateurs (id) ON DELETE CASCADE
);

CREATE INDEX ix_notifications_cree_le ON notifications (cree_le);
CREATE INDEX ix_notifications_destinataire_id ON notifications (destinataire_id);
CREATE INDEX ix_notifications_evenement ON notifications (evenement);

CREATE TABLE signalements (
	id SERIAL NOT NULL, 
	auteur_id INTEGER NOT NULL, 
	categorie VARCHAR(32) NOT NULL, 
	type_code VARCHAR(4), 
	description TEXT NOT NULL, 
	commune_id INTEGER, 
	wilaya VARCHAR(80) NOT NULL, 
	commune VARCHAR(80) NOT NULL, 
	adresse VARCHAR(200), 
	latitude FLOAT, 
	longitude FLOAT, 
	source_position VARCHAR(16), 
	nombre_personnes INTEGER NOT NULL, 
	degats JSON NOT NULL, 
	photo_fichier VARCHAR(80), 
	statut VARCHAR(16) NOT NULL, 
	gravite INTEGER, 
	module_id INTEGER, 
	motif_decision TEXT, 
	decide_par_id INTEGER, 
	decide_le TIMESTAMP WITH TIME ZONE, 
	cree_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(auteur_id) REFERENCES utilisateurs (id), 
	FOREIGN KEY(type_code) REFERENCES types_catastrophe (code), 
	FOREIGN KEY(commune_id) REFERENCES territoires (id), 
	FOREIGN KEY(module_id) REFERENCES modules (id), 
	FOREIGN KEY(decide_par_id) REFERENCES utilisateurs (id)
);

CREATE INDEX ix_signalements_auteur_id ON signalements (auteur_id);
CREATE INDEX ix_signalements_categorie ON signalements (categorie);
CREATE INDEX ix_signalements_commune_id ON signalements (commune_id);
CREATE INDEX ix_signalements_cree_le ON signalements (cree_le);
CREATE INDEX ix_signalements_statut ON signalements (statut);

CREATE TABLE interventions (
	id SERIAL NOT NULL, 
	signalement_id INTEGER NOT NULL, 
	module_id INTEGER NOT NULL, 
	responsable_id INTEGER NOT NULL, 
	etat VARCHAR(16) NOT NULL, 
	debut TIMESTAMP WITH TIME ZONE NOT NULL, 
	fin TIMESTAMP WITH TIME ZONE, 
	motif_hors_controle TEXT, 
	pcf_saisi_le TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(signalement_id) REFERENCES signalements (id), 
	FOREIGN KEY(module_id) REFERENCES modules (id), 
	FOREIGN KEY(responsable_id) REFERENCES utilisateurs (id)
);

CREATE INDEX ix_interventions_etat ON interventions (etat);
CREATE INDEX ix_interventions_module_id ON interventions (module_id);
CREATE INDEX ix_interventions_signalement_id ON interventions (signalement_id);

CREATE TABLE routages (
	id SERIAL NOT NULL, 
	signalement_id INTEGER NOT NULL, 
	module_id INTEGER NOT NULL, 
	destinataire_id INTEGER NOT NULL, 
	motif VARCHAR(16) NOT NULL, 
	envoye_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	lu_le TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(signalement_id) REFERENCES signalements (id) ON DELETE CASCADE, 
	FOREIGN KEY(module_id) REFERENCES modules (id), 
	FOREIGN KEY(destinataire_id) REFERENCES utilisateurs (id)
);

CREATE INDEX ix_routages_destinataire_id ON routages (destinataire_id);
CREATE INDEX ix_routages_module_id ON routages (module_id);
CREATE INDEX ix_routages_signalement_id ON routages (signalement_id);

CREATE TABLE affectations (
	id SERIAL NOT NULL, 
	intervention_id INTEGER NOT NULL, 
	agent_id INTEGER NOT NULL, 
	etat VARCHAR(16) NOT NULL, 
	compte_rendu TEXT, 
	alerte_niveau VARCHAR(16), 
	alerte_message TEXT, 
	alerte_le TIMESTAMP WITH TIME ZONE, 
	affecte_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	maj_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(intervention_id) REFERENCES interventions (id) ON DELETE CASCADE, 
	FOREIGN KEY(agent_id) REFERENCES utilisateurs (id)
);

CREATE INDEX ix_affectations_agent_id ON affectations (agent_id);
CREATE INDEX ix_affectations_intervention_id ON affectations (intervention_id);

CREATE TABLE demandes_appui (
	id SERIAL NOT NULL, 
	intervention_id INTEGER NOT NULL, 
	module_sollicite_id INTEGER NOT NULL, 
	demandeur_id INTEGER NOT NULL, 
	etat VARCHAR(16) NOT NULL, 
	cree_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(intervention_id) REFERENCES interventions (id) ON DELETE CASCADE, 
	FOREIGN KEY(module_sollicite_id) REFERENCES modules (id), 
	FOREIGN KEY(demandeur_id) REFERENCES utilisateurs (id)
);

CREATE INDEX ix_demandes_appui_intervention_id ON demandes_appui (intervention_id);

CREATE TABLE demandes_declenchement (
	id SERIAL NOT NULL, 
	niveau VARCHAR(12) NOT NULL, 
	territoire_id INTEGER NOT NULL, 
	origine VARCHAR(20) NOT NULL, 
	auteur_id INTEGER, 
	intervention_id INTEGER, 
	signalement_id INTEGER, 
	type_code VARCHAR(4), 
	motif TEXT NOT NULL, 
	exercice BOOLEAN NOT NULL, 
	etat VARCHAR(12) NOT NULL, 
	motif_refus TEXT, 
	cree_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	traitee_le TIMESTAMP WITH TIME ZONE, 
	traitee_par_id INTEGER, 
	relances INTEGER NOT NULL, 
	derniere_relance_le TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(territoire_id) REFERENCES territoires (id), 
	FOREIGN KEY(auteur_id) REFERENCES utilisateurs (id), 
	FOREIGN KEY(intervention_id) REFERENCES interventions (id), 
	FOREIGN KEY(signalement_id) REFERENCES signalements (id), 
	FOREIGN KEY(type_code) REFERENCES types_catastrophe (code), 
	FOREIGN KEY(traitee_par_id) REFERENCES utilisateurs (id)
);

CREATE INDEX ix_demandes_declenchement_etat ON demandes_declenchement (etat);
CREATE INDEX ix_demandes_declenchement_territoire_id ON demandes_declenchement (territoire_id);
CREATE UNIQUE INDEX uq_demande_en_attente ON demandes_declenchement (territoire_id, signalement_id) WHERE etat = 'en_attente' AND signalement_id IS NOT NULL;

CREATE TABLE plans (
	id SERIAL NOT NULL, 
	niveau VARCHAR(12) NOT NULL, 
	territoire_id INTEGER NOT NULL, 
	type_code VARCHAR(4) NOT NULL, 
	phase VARCHAR(16) NOT NULL, 
	etat VARCHAR(12) NOT NULL, 
	plan_englobant_id INTEGER, 
	declenche_par_id INTEGER NOT NULL, 
	motif TEXT NOT NULL, 
	declenche_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	leve_le TIMESTAMP WITH TIME ZONE, 
	leve_par_id INTEGER, 
	motif_levee TEXT, 
	exercice BOOLEAN NOT NULL, 
	demande_origine_id INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(territoire_id) REFERENCES territoires (id), 
	FOREIGN KEY(type_code) REFERENCES types_catastrophe (code), 
	FOREIGN KEY(plan_englobant_id) REFERENCES plans (id), 
	FOREIGN KEY(declenche_par_id) REFERENCES utilisateurs (id), 
	FOREIGN KEY(leve_par_id) REFERENCES utilisateurs (id), 
	FOREIGN KEY(demande_origine_id) REFERENCES demandes_declenchement (id)
);

CREATE INDEX ix_plans_etat ON plans (etat);
CREATE INDEX ix_plans_territoire_id ON plans (territoire_id);
CREATE UNIQUE INDEX uq_plan_actif_type ON plans (territoire_id, type_code) WHERE etat = 'declenche';

CREATE TABLE mises_en_alerte (
	id SERIAL NOT NULL, 
	territoire_id INTEGER NOT NULL, 
	plan_source_id INTEGER NOT NULL, 
	raison VARCHAR(20) NOT NULL, 
	debut TIMESTAMP WITH TIME ZONE NOT NULL, 
	levee TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(territoire_id) REFERENCES territoires (id), 
	FOREIGN KEY(plan_source_id) REFERENCES plans (id) ON DELETE CASCADE
);

CREATE INDEX ix_mises_en_alerte_plan_source_id ON mises_en_alerte (plan_source_id);
CREATE INDEX ix_mises_en_alerte_territoire_id ON mises_en_alerte (territoire_id);

CREATE TABLE modules_mobilises (
	id SERIAL NOT NULL, 
	plan_id INTEGER NOT NULL, 
	module_id INTEGER NOT NULL, 
	mobilise_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	libere_le TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(plan_id) REFERENCES plans (id) ON DELETE CASCADE, 
	FOREIGN KEY(module_id) REFERENCES modules (id)
);

CREATE INDEX ix_modules_mobilises_plan_id ON modules_mobilises (plan_id);

CREATE TABLE participations (
	id SERIAL NOT NULL, 
	plan_id INTEGER NOT NULL, 
	agent_id INTEGER NOT NULL, 
	module_id INTEGER NOT NULL, 
	etat VARCHAR(14) NOT NULL, 
	appele_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	confirme_le TIMESTAMP WITH TIME ZONE, 
	libere_le TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(plan_id) REFERENCES plans (id) ON DELETE CASCADE, 
	FOREIGN KEY(agent_id) REFERENCES utilisateurs (id), 
	FOREIGN KEY(module_id) REFERENCES modules (id)
);

CREATE INDEX ix_participations_agent_id ON participations (agent_id);
CREATE INDEX ix_participations_plan_id ON participations (plan_id);

-- Journal en ajout seul (RG-O20) : la base refuse toute modification ou suppression.
CREATE OR REPLACE FUNCTION journal_ajout_seul() RETURNS trigger AS $$ BEGIN RAISE EXCEPTION 'Le journal est en ajout seul.'; END; $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS journal_ajout_seul ON journal;
CREATE TRIGGER journal_ajout_seul BEFORE UPDATE OR DELETE ON journal FOR EACH ROW EXECUTE FUNCTION journal_ajout_seul();

-- Référentiel des huit rôles et de leurs permissions (synchronisé aussi par l'API au démarrage).
INSERT INTO permissions (code, libelle) VALUES ('signalement:creer', 'Signaler une catastrophe') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('signalement:lire_propres', 'Suivre ses propres signalements') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('module:alertes_lire', 'Recevoir les alertes de son module sur son territoire') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('signalement:valider', 'Confirmer ou rejeter un signalement et fixer la gravité') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('intervention:lire', 'Suivre les interventions') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('intervention:gerer', 'Lancer une intervention, affecter des agents, demander un appui, clôturer') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('intervention:hors_controle', 'Déclarer une situation « hors de contrôle » et prévenir le PCF') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('plan:demander', 'Demander au président de l''APC de déclencher le plan ORSEC') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('agent:taches', 'Disponibilité, tâches, comptes rendus, alerte du PCO et réponse aux appels') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('demande:traiter', 'Accepter ou refuser une demande de déclenchement') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('plan:declencher', 'Déclencher, changer la phase et lever le plan de son niveau') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('plan:lire', 'Consulter les plans actifs et les territoires en alerte') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('effectifs:lire', 'Consulter les effectifs d''un plan') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('compte:gerer', 'Créer, modifier et désactiver les comptes de sa wilaya (jamais un administrateur)') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('role:lire', 'Consulter les rôles et leurs permissions') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('referentiel:gerer', 'Gérer les communes et le voisinage de sa wilaya, les modules, les types et les paramètres') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('journal:lire', 'Consulter le journal des décisions') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('signalement:moderer', 'Consulter l''historique des signalements de sa wilaya et bannir un auteur abusif') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('moyen:gerer', 'Recenser les moyens matériels de son module dans sa commune et indiquer leur état') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO permissions (code, libelle) VALUES ('moyen:lire_tous', 'Consulter les moyens matériels de son territoire') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle;
INSERT INTO roles (code, libelle, groupe, description) VALUES ('citoyen', 'Citoyen', 'Population', 'Signale une catastrophe, suit ses signalements et reçoit les consignes de sa commune.') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle, groupe = EXCLUDED.groupe, description = EXCLUDED.description;
INSERT INTO roles (code, libelle, groupe, description) VALUES ('agent_module', 'Agent de module', 'Module d''intervention', 'Indique sa disponibilité, suit ses tâches, rend compte, alerte son PCO et répond aux appels.') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle, groupe = EXCLUDED.groupe, description = EXCLUDED.description;
INSERT INTO roles (code, libelle, groupe, description) VALUES ('responsable_module', 'Responsable de module (PCO)', 'Module d''intervention', 'Reçoit les alertes des citoyens, confirme, envoie ses agents et prévient le PCF si la situation lui échappe.') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle, groupe = EXCLUDED.groupe, description = EXCLUDED.description;
INSERT INTO roles (code, libelle, groupe, description) VALUES ('directeur_module', 'Directeur de module (PCF)', 'Module d''intervention', 'Reçoit les situations hors de contrôle des PCO et demande au président de l''APC de déclencher le plan ORSEC.') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle, groupe = EXCLUDED.groupe, description = EXCLUDED.description;
INSERT INTO roles (code, libelle, groupe, description) VALUES ('president_apc', 'Président de l''APC', 'Autorité', 'Traite les demandes, déclenche, change la phase et lève le plan communal.') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle, groupe = EXCLUDED.groupe, description = EXCLUDED.description;
INSERT INTO roles (code, libelle, groupe, description) VALUES ('wali', 'Wali', 'Autorité', 'Traite les demandes, déclenche, change la phase et lève le plan de wilaya.') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle, groupe = EXCLUDED.groupe, description = EXCLUDED.description;
INSERT INTO roles (code, libelle, groupe, description) VALUES ('ministre', 'Ministre de l''Intérieur', 'Autorité', 'Traite les demandes, déclenche, change la phase et lève le plan national.') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle, groupe = EXCLUDED.groupe, description = EXCLUDED.description;
INSERT INTO roles (code, libelle, groupe, description) VALUES ('admin', 'Administrateur', 'Administration', 'Gère sa wilaya : comptes, communes et voisinage, historique des signalements (bannir un auteur abusif), modules, table « type → modules », paramètres.') ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle, groupe = EXCLUDED.groupe, description = EXCLUDED.description;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('citoyen', 'signalement:creer') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('citoyen', 'signalement:lire_propres') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('agent_module', 'agent:taches') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('responsable_module', 'effectifs:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('responsable_module', 'intervention:gerer') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('responsable_module', 'intervention:hors_controle') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('responsable_module', 'intervention:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('responsable_module', 'module:alertes_lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('responsable_module', 'moyen:gerer') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('responsable_module', 'plan:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('responsable_module', 'signalement:valider') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('directeur_module', 'effectifs:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('directeur_module', 'intervention:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('directeur_module', 'moyen:lire_tous') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('directeur_module', 'plan:demander') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('directeur_module', 'plan:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('president_apc', 'demande:traiter') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('president_apc', 'effectifs:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('president_apc', 'intervention:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('president_apc', 'moyen:lire_tous') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('president_apc', 'plan:declencher') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('president_apc', 'plan:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('wali', 'demande:traiter') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('wali', 'effectifs:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('wali', 'intervention:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('wali', 'moyen:lire_tous') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('wali', 'plan:declencher') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('wali', 'plan:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('ministre', 'demande:traiter') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('ministre', 'effectifs:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('ministre', 'intervention:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('ministre', 'moyen:lire_tous') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('ministre', 'plan:declencher') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('ministre', 'plan:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('admin', 'compte:gerer') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('admin', 'journal:lire') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('admin', 'referentiel:gerer') ON CONFLICT DO NOTHING;
INSERT INTO role_permissions (role_code, permission_code) VALUES ('admin', 'signalement:moderer') ON CONFLICT DO NOTHING;
