"""The two places that carry the publisher's balance notices, as the data lists them."""

STEAMNEWS = {
    "id": "steamnews", "name": "Smilegate (notices on Steam)",
    "attribution": "Balance changes: Epic Seven, Smilegate.",
    "url": "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"
           "?appid=5019180&count=100&maxlength=0",
    "permission": "The publisher's posts from Steam's public news service. Private use only; "
                  "not to be published.",
}
E7BARON = {
    "id": "e7baron", "name": "E7Baron (mirror of the publisher's notices)",
    "attribution": "Older balance notices: Smilegate's, read from E7Baron.",
    "url": "https://e7baron.com/news/",
    "permission": "No restriction on this use is named; that is no permission. Stops if they "
                  "object. Private use only; not to be published.",
}
