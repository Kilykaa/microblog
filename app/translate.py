import requests
from flask_babel import _


def translate(text, source_language, dest_language):
    if source_language == dest_language:
        return text

    try:
        response = requests.get(
            'https://api.mymemory.translated.net/get',
            params={
                'q': text.strip(),
                'langpair': f'{source_language}|{dest_language}'
            },
            timeout=10
        )

        response.raise_for_status()
        data = response.json()

        if data.get('responseStatus') != 200:
            return _('Error: translation failed.')

        return data['responseData']['translatedText']

    except (requests.RequestException, ValueError, KeyError):
        return _('Error: translation failed.')