#This is the file to add new documents (games) to our dataset.
#The main idea is that when a user adds a game, we update every data structure that holds words,
#In a way that doesn't leave the index broken while the searches keep on working.
from tokenizer import tokenize
from lexicon import add_words_to_lexicon
from forward_index import count_tokens

#Preparing one new game for adding: checking it, tokenizing it, and adding its words to the lexicon and counting them.
#record is a dict with a title and a body, known_ids is the set of app ids that already exist.
def add_document(record, lexicon, known_ids):
    #Tokenizing the title and the body separately, the same way the build does it.
    #So the counts of an added game mean the same thing as the counts of the 50,000 original games.
    title_tokens = tokenize(record["title"])
    body_tokens = tokenize(record["body"])

    #Rejecting a game whose title has no words (blank, or only symbols).
    #Such a game cannot be found by its name, and title matches count more in ranking, so it would rank badly.
    #The body is allowed to be empty, because a text file with one line has a title and no description.
    if not title_tokens:
        raise ValueError("The title has no searchable words.")

    #Using the app id from the record if it has one, otherwise the largest existing id plus 1.
    #The duplicate check will go here once i ask sir faisal.
    app_id = record.get("app_id")
    if app_id is None:
        app_id = max(known_ids, default=0) + 1
    else:
        app_id = int(app_id)

    #Tokenizing the words of the new game.
    #Adding them to lexicon so that before counting tokens, so that if there are new words that aren't present in the lexicon 
    #they get added and are assigned new word ids.
    games_words = title_tokens + body_tokens
    add_words_to_lexicon(games_words, lexicon)

    doc_counts = count_tokens(title_tokens, body_tokens, lexicon)
    return app_id, doc_counts


