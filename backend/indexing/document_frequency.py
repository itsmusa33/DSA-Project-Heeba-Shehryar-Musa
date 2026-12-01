# File for building, saving and loading document frequency values for the inverted index.

import argparse
import json
import os

from inverted_index import load_inverted_index


def build_document_frequency(inverted_index):
    # Tells us how many documents contain a word.
    # Each word ID has a list of document IDs (postings).
    # Length of that list gives us its document frequency.

    document_frequency = {}

    for word_id, postings in inverted_index.items():

        # Count the number of documents containing this word.
        document_frequency[word_id] = len(postings)

    return document_frequency


def save_document_frequency(document_frequency, path):
    # Get the folder where the file will be saved.
    folder = os.path.dirname(path)

    # Create the folder if it does not already exist.
    if folder:
        os.makedirs(folder, exist_ok=True)

    # Save the document frequency dictionary as a JSON file.
    with open(path, "w", encoding="utf-8") as file:
        json.dump(document_frequency, file)


def load_document_frequency(path):
    # Open the previously saved document frequency file.
    with open(path, "r", encoding="utf-8") as file:
        raw = json.load(file)

    # JSON automatically converts dictionary keys into strings.
    # Convert the word IDs back into integers before returning.
    return {int(word_id): count for word_id, count in raw.items()}


def main():
    # Set up command-line arguments.
    parser = argparse.ArgumentParser()

    # Specify the folder containing the inverted index.
    parser.add_argument("--index", default="data")

    args = parser.parse_args()

    # Load the existing inverted index.
    inverted_index_path = os.path.join(
        args.index, "inverted_index.json"
    )

    inverted_index = load_inverted_index(inverted_index_path)

    # Calculates document frequency for every word.
    document_frequency = build_document_frequency(inverted_index)

    # Saves the results in the same index folder.
    output_path = os.path.join(
        args.index, "document_frequency.json"
    )

    save_document_frequency(document_frequency, output_path)

    # Display number of words processed and the output location.
    print("Words counted:", len(document_frequency))
    print("Saved to:", output_path)

if __name__ == "__main__":
    main()