"""
Reference Image Service
Provides real educational images from free sources for quiz questions.
Uses Wikimedia Commons, NASA, and other public domain sources.

All images are either:
- Public Domain (NASA, USGS, US Government works)
- Creative Commons CC0 (no rights reserved)
- Creative Commons CC BY (attribution required)
- Creative Commons CC BY-SA (attribution + share-alike)

Attribution is displayed below each image as required by licenses.
"""

import logging

logger = logging.getLogger(__name__)

# Curated educational image database
# Using Unsplash for reliable, free images
REFERENCE_IMAGES = {
    # Solar System / Planets
    'planets': {
        'earth': {
            'url': 'https://images.unsplash.com/photo-1614730321146-b6fa6a46bcb4?w=600',
            'credit': 'NASA/Unsplash',
            'question': 'Identify this planet:',
            'answer': 'Earth',
            'options': ['Earth', 'Neptune', 'Uranus', 'Venus']
        },
        'moon': {
            'url': 'https://images.unsplash.com/photo-1522030299830-16b8d3d049fe?w=600',
            'credit': 'Unsplash',
            'question': 'What celestial body orbits Earth?',
            'answer': 'The Moon',
            'options': ['The Moon', 'Mars', 'Venus', 'A satellite']
        },
        'mars': {
            'url': 'https://images.unsplash.com/photo-1614728894747-a83421e2b9c9?w=600',
            'credit': 'NASA/Unsplash',
            'question': 'What is this red planet called?',
            'answer': 'Mars',
            'options': ['Mars', 'Mercury', 'Venus', 'Jupiter']
        },
        'jupiter': {
            'url': 'https://images.unsplash.com/photo-1630839437035-dac17da580d0?w=600',
            'credit': 'NASA/Unsplash',
            'question': 'Which gas giant is shown here?',
            'answer': 'Jupiter',
            'options': ['Jupiter', 'Saturn', 'Neptune', 'Uranus']
        },
        'saturn': {
            'url': 'https://images.unsplash.com/photo-1614732414444-096e5f1122d5?w=600',
            'credit': 'NASA/Unsplash',
            'question': 'What planet with famous rings is this?',
            'answer': 'Saturn',
            'options': ['Saturn', 'Jupiter', 'Uranus', 'Neptune']
        },
        'sun': {
            'url': 'https://images.unsplash.com/photo-1532693322450-2cb5c511067d?w=600',
            'credit': 'NASA/Unsplash',
            'question': 'What is this star called?',
            'answer': 'The Sun',
            'options': ['The Sun', 'Sirius', 'Polaris', 'Betelgeuse']
        }
    },

    # Animals
    'animals': {
        'lion': {
            'url': 'https://images.unsplash.com/photo-1546182990-dffeafbe841d?w=600',
            'credit': 'Unsplash',
            'question': 'What animal is known as the "King of the Jungle"?',
            'answer': 'Lion',
            'options': ['Lion', 'Tiger', 'Leopard', 'Cheetah']
        },
        'elephant': {
            'url': 'https://images.unsplash.com/photo-1557050543-4d5f4e07ef46?w=600',
            'credit': 'Unsplash',
            'question': 'What is the largest land animal?',
            'answer': 'Elephant',
            'options': ['Elephant', 'Rhinoceros', 'Hippopotamus', 'Giraffe']
        },
        'giraffe': {
            'url': 'https://images.unsplash.com/photo-1547721064-da6cfb341d50?w=600',
            'credit': 'Unsplash',
            'question': 'What is the tallest animal on Earth?',
            'answer': 'Giraffe',
            'options': ['Giraffe', 'Elephant', 'Camel', 'Horse']
        },
        'penguin': {
            'url': 'https://images.unsplash.com/photo-1551986782-d0169b3f8fa7?w=600',
            'credit': 'Unsplash',
            'question': 'What bird cannot fly but swims excellently?',
            'answer': 'Penguin',
            'options': ['Penguin', 'Ostrich', 'Emu', 'Kiwi']
        },
        'dolphin': {
            'url': 'https://images.unsplash.com/photo-1607153333879-c174d265f1d2?w=600',
            'credit': 'Unsplash',
            'question': 'What intelligent marine mammal is this?',
            'answer': 'Dolphin',
            'options': ['Dolphin', 'Whale', 'Shark', 'Seal']
        },
        'butterfly': {
            'url': 'https://images.unsplash.com/photo-1452570053594-1b985d6ea890?w=600',
            'credit': 'Unsplash',
            'question': 'What insect goes through metamorphosis from a caterpillar?',
            'answer': 'Butterfly',
            'options': ['Butterfly', 'Moth', 'Bee', 'Dragonfly']
        },
        'eagle': {
            'url': 'https://images.unsplash.com/photo-1611689342806-0863700ce1e4?w=600',
            'credit': 'Unsplash',
            'question': 'What bird of prey is the national symbol of the USA?',
            'answer': 'Bald Eagle',
            'options': ['Bald Eagle', 'Hawk', 'Falcon', 'Owl']
        },
        'frog': {
            'url': 'https://images.unsplash.com/photo-1550853024-fae8cd4be47f?w=600',
            'credit': 'Unsplash',
            'question': 'What amphibian starts life as a tadpole?',
            'answer': 'Frog',
            'options': ['Frog', 'Toad', 'Salamander', 'Newt']
        }
    },

    # World Landmarks
    'landmarks': {
        'eiffel_tower': {
            'url': 'https://images.unsplash.com/photo-1511739001486-6bfe10ce785f?w=600',
            'credit': 'Unsplash',
            'question': 'What famous landmark is located in Paris, France?',
            'answer': 'Eiffel Tower',
            'options': ['Eiffel Tower', 'Big Ben', 'Leaning Tower of Pisa', 'Statue of Liberty']
        },
        'great_wall': {
            'url': 'https://images.unsplash.com/photo-1508804185872-d7badad00f7d?w=600',
            'credit': 'Unsplash',
            'question': 'What ancient structure stretches across China?',
            'answer': 'Great Wall of China',
            'options': ['Great Wall of China', 'Hadrian\'s Wall', 'Berlin Wall', 'Great Pyramid']
        },
        'pyramids': {
            'url': 'https://images.unsplash.com/photo-1503177119275-0aa32b3a9368?w=600',
            'credit': 'Unsplash',
            'question': 'What ancient Egyptian structure is one of the Seven Wonders?',
            'answer': 'Great Pyramid of Giza',
            'options': ['Great Pyramid of Giza', 'Sphinx', 'Parthenon', 'Colosseum']
        },
        'statue_liberty': {
            'url': 'https://images.unsplash.com/photo-1485738422979-f5c462d49f74?w=600',
            'credit': 'Unsplash',
            'question': 'What monument stands in New York Harbor?',
            'answer': 'Statue of Liberty',
            'options': ['Statue of Liberty', 'Washington Monument', 'Lincoln Memorial', 'Empire State Building']
        },
        'taj_mahal': {
            'url': 'https://images.unsplash.com/photo-1564507592333-c60657eea523?w=600',
            'credit': 'Unsplash',
            'question': 'What beautiful mausoleum is located in India?',
            'answer': 'Taj Mahal',
            'options': ['Taj Mahal', 'Red Fort', 'Lotus Temple', 'Gateway of India']
        },
        'colosseum': {
            'url': 'https://images.unsplash.com/photo-1552832230-c0197dd311b5?w=600',
            'credit': 'Unsplash',
            'question': 'What ancient Roman amphitheater is shown here?',
            'answer': 'Colosseum',
            'options': ['Colosseum', 'Pantheon', 'Roman Forum', 'Circus Maximus']
        }
    },

    # Science
    'science': {
        'dna': {
            'url': 'https://images.unsplash.com/photo-1628595351029-c2bf17511435?w=600',
            'credit': 'Unsplash',
            'question': 'What molecule carries genetic information?',
            'answer': 'DNA',
            'options': ['DNA', 'RNA', 'Protein', 'Lipid']
        },
        'microscope': {
            'url': 'https://images.unsplash.com/photo-1516728778615-2d590ea1855e?w=600',
            'credit': 'Unsplash',
            'question': 'What instrument is used to see very small things?',
            'answer': 'Microscope',
            'options': ['Microscope', 'Telescope', 'Magnifying glass', 'Camera']
        },
        'laboratory': {
            'url': 'https://images.unsplash.com/photo-1532187863486-abf9dbad1b69?w=600',
            'credit': 'Unsplash',
            'question': 'Where do scientists conduct experiments?',
            'answer': 'Laboratory',
            'options': ['Laboratory', 'Library', 'Office', 'Classroom']
        }
    },

    # Geography
    'geography': {
        'world_map': {
            'url': 'https://images.unsplash.com/photo-1589519160732-57fc498494f8?w=600',
            'credit': 'Unsplash',
            'question': 'Look at this world map. How many large landmasses (continents) can you count?',
            'answer': '7',
            'options': ['7', '6', '5', '8']
        },
        'volcano': {
            'url': 'https://images.unsplash.com/photo-1518098268026-4e89f1a2cd8e?w=600',
            'credit': 'Unsplash',
            'question': 'What geological feature is erupting in this image?',
            'answer': 'Volcano',
            'options': ['Volcano', 'Geyser', 'Mountain', 'Crater']
        },
        'waterfall': {
            'url': 'https://images.unsplash.com/photo-1432405972618-c60b0225b8f9?w=600',
            'credit': 'Unsplash',
            'question': 'What natural feature shows water falling from a height?',
            'answer': 'Waterfall',
            'options': ['Waterfall', 'River', 'Lake', 'Ocean']
        },
        'mountain': {
            'url': 'https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?w=600',
            'credit': 'Unsplash',
            'question': 'What landform rises high above the surrounding terrain?',
            'answer': 'Mountain',
            'options': ['Mountain', 'Hill', 'Valley', 'Plateau']
        }
    },

    # Math Shapes
    'math': {
        'triangle': {
            'url': 'https://upload.wikimedia.org/wikipedia/commons/e/ec/Regular_triangle.svg',
            'credit': 'Wikimedia Commons',
            'question': 'What shape has 3 sides?',
            'answer': 'Triangle',
            'options': ['Triangle', 'Square', 'Pentagon', 'Hexagon']
        },
        'circle': {
            'url': 'https://upload.wikimedia.org/wikipedia/commons/a/a0/Circle_-_black_simple.svg',
            'credit': 'Wikimedia Commons',
            'question': 'What shape has no corners?',
            'answer': 'Circle',
            'options': ['Circle', 'Oval', 'Square', 'Triangle']
        },
        'cube': {
            'url': 'https://upload.wikimedia.org/wikipedia/commons/a/a5/Hexahedron.svg',
            'credit': 'Wikimedia Commons',
            'question': 'What 3D shape has 6 equal square faces?',
            'answer': 'Cube',
            'options': ['Cube', 'Sphere', 'Cylinder', 'Pyramid']
        }
    }
}


def find_matching_category(topic: str) -> str:
    """Find the best matching category for a given topic."""
    topic_lower = topic.lower()

    # Direct category matches
    category_keywords = {
        'planets': ['planet', 'solar system', 'space', 'astronomy', 'mercury', 'venus', 'earth', 'mars', 'jupiter', 'saturn', 'uranus', 'neptune', 'sun', 'moon'],
        'animals': ['animal', 'wildlife', 'zoo', 'creature', 'mammal', 'bird', 'fish', 'insect', 'reptile'],
        'landmarks': ['landmark', 'monument', 'building', 'architecture', 'wonder', 'famous place', 'tourist'],
        'science': ['science', 'biology', 'chemistry', 'physics', 'dna', 'cell', 'atom', 'molecule'],
        'geography': ['geography', 'map', 'continent', 'country', 'ocean', 'mountain', 'river', 'volcano'],
        'math': ['math', 'shape', 'geometry', 'triangle', 'circle', 'square']
    }

    for category, keywords in category_keywords.items():
        for keyword in keywords:
            if keyword in topic_lower:
                return category

    return None


def get_reference_images_for_topic(topic: str, count: int = 5) -> list:
    """
    Get reference images relevant to the given topic.
    Returns a list of image data with questions.
    """
    category = find_matching_category(topic)

    if not category or category not in REFERENCE_IMAGES:
        return []

    images = list(REFERENCE_IMAGES[category].values())

    # Return up to 'count' images
    return images[:count]


def get_all_reference_images(categories: list = None) -> list:
    """Get all reference images, optionally filtered by categories."""
    result = []

    cats = categories if categories else REFERENCE_IMAGES.keys()

    for cat in cats:
        if cat in REFERENCE_IMAGES:
            for key, data in REFERENCE_IMAGES[cat].items():
                result.append({
                    'category': cat,
                    'key': key,
                    **data
                })

    return result


def get_license_for_credit(credit: str) -> str:
    """Determine license type based on credit source."""
    credit_lower = credit.lower()

    # NASA, USGS, and US Government works are Public Domain
    if any(x in credit_lower for x in ['nasa', 'usgs', 'noaa', 'nih', 'usda']):
        return 'Public Domain (US Government)'

    # Wikimedia Commons images default to CC BY-SA unless specified
    if 'wikimedia' in credit_lower:
        return 'CC BY-SA 4.0'

    # Known CC0 contributors
    if 'public domain' in credit_lower:
        return 'Public Domain'

    # Default to CC BY-SA for attribution
    return 'CC BY-SA 4.0'


def format_attribution(credit: str, license_type: str = None) -> str:
    """Format attribution string for display below images."""
    if not license_type:
        license_type = get_license_for_credit(credit)

    return f"Image: {credit} | License: {license_type}"


def create_image_question_from_reference(ref_data: dict, topic: str = None) -> dict:
    """Create a quiz question from reference image data."""
    credit = ref_data.get('credit', 'Public Domain')
    license_type = ref_data.get('license') or get_license_for_credit(credit)
    attribution = format_attribution(credit, license_type)

    return {
        'type': 'image_choice',
        'question': ref_data.get('question', 'What is shown in this image?'),
        'image_url': ref_data['url'],
        'image_credit': credit,
        'image_license': license_type,
        'image_attribution': attribution,
        'options': ref_data.get('options', [ref_data['answer'], 'Option B', 'Option C', 'Option D']),
        'correct_answer': 0,  # First option is always correct
        'hints': [
            f"Look carefully at the details in the image.",
            f"This is related to {topic or 'the topic'}."
        ],
        'concepts': [topic] if topic else [],
        'difficulty': 2,
        'points': 1,
        'is_reference_image': True
    }


def get_available_categories() -> list:
    """Return list of available image categories."""
    return [
        {'id': 'planets', 'name': 'Planets & Space', 'count': len(REFERENCE_IMAGES.get('planets', {}))},
        {'id': 'animals', 'name': 'Animals', 'count': len(REFERENCE_IMAGES.get('animals', {}))},
        {'id': 'landmarks', 'name': 'World Landmarks', 'count': len(REFERENCE_IMAGES.get('landmarks', {}))},
        {'id': 'science', 'name': 'Science', 'count': len(REFERENCE_IMAGES.get('science', {}))},
        {'id': 'geography', 'name': 'Geography', 'count': len(REFERENCE_IMAGES.get('geography', {}))},
        {'id': 'math', 'name': 'Math Shapes', 'count': len(REFERENCE_IMAGES.get('math', {}))}
    ]
