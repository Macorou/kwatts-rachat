# Intégration « kWatts Rachat » : note de conception

## But
Publier dans Home Assistant les données de rachat du compte client kWatts, en
complément de `daxharry/hacs_kwatts` (couleur du jour, prix estimé, spot).

## Choix retenus
- Les vrais chiffres de revente sont ceux de « Ma place de marché » (calculés
  avec les données Enedis, donc en retard de plusieurs jours).
- Connexion avec e-mail et mot de passe mémorisés dans Home Assistant, pour une
  reconnexion automatique.

## Contraintes
- Lecture seule : aucune requête qui modifie le compte.
- Aucun identifiant ni jeton dans le code, les journaux ou les tests.
- Domaine `kwatts_rachat`, entités `sensor.kwatts_rachat_*` : aucun conflit avec
  le domaine `kwatts`.
- Aucune donnée de compte réelle dans le dépôt.

## Approches envisagées
1. **API JSON interne du site (retenue)** : les mêmes requêtes que les pages
   « Tableau de bord », « Ma place de marché » et « Mes gains ». Non documentée,
   peut changer sans préavis.
2. API publique avec clé : ne donne que la couleur du jour, déjà couverte.
3. Lecture des pages HTML : impossible sans navigateur (application React) et
   plus fragile.

## Authentification
`POST /api_front/login/` avec e-mail et mot de passe renvoie un jeton de session,
envoyé ensuite en `Authorization: Bearer`. Le jeton reste en mémoire. Un 401
(`{"message":"unauthorized"}`) déclenche une seule reconnexion. Si la connexion
est refusée, Home Assistant demande de ressaisir le mot de passe. Celui-ci est
stocké chiffré (Fernet), la clé dans `.storage/kwatts_rachat.key` : protection
contre la lecture de la configuration seule, pas contre l'accès à tous les
fichiers.

## Structure
- `api.py` : connexion, reconnexion, erreurs. Sans dépendance à Home Assistant.
- `data.py` : requêtes à faire et calcul des valeurs. Sans dépendance à Home Assistant.
- `coordinator.py` : actualisation toutes les 6 heures.
- `config_flow.py` : saisie dans l'interface et ressaisie du mot de passe.
- `sensor.py` : capteurs.

## Hors périmètre
PDF (contrat, autorisations), IBAN, retraits, consommation (déjà fournie par le
Linky), communautés.
